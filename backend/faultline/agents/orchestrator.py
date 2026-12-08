"""Durable DAG multi-agent orchestrator with SQLite checkpoint recovery and WebSocket streaming."""

import asyncio
import json
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from faultline.agents.contracts import AgentRoleName, InvestigationContext
from faultline.agents.provenance import ProvAgentTracker
from faultline.agents.roles import (
    run_adversarial_falsifier,
    run_causal_diagnoser,
    run_remediation_architect,
    run_security_auditor,
    run_supervisor_plan,
    run_topology_analyst,
)
from faultline.ingestion.diagram_parser import parse_diagram
from faultline.ingestion.iac_parser import parse_iac_yaml
from faultline.ingestion.policy_parser import parse_policy_yaml
from faultline.ingestion.telemetry_parser import parse_telemetry_jsonl
from faultline.llm.router import llm_router
from faultline.models.db import (
    AgentCheckpointRow,
    AgentMessageRow,
    ApprovalRequestRow,
    DriftReportRow,
    InvestigationRow,
    ProvRecordRow,
    TopologySnapshotRow,
    WorkspaceRow,
)
from faultline.models.schemas import (
    AgentEventPayload,
    CausalReport,
    DriftReport,
    HypothesisAssessment,
    OptimizationResult,
    SimulationResult,
)
from faultline.security.audit import append_audit_event


class InvestigationStreamHub:
    """Thread-safe WebSocket broadcast hub keyed by investigation_id."""

    def __init__(self) -> None:
        self._queues: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]]] = defaultdict(list)

    def subscribe(self, investigation_id: str) -> asyncio.Queue[dict[str, Any]]:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._queues[investigation_id].append((loop, q))
        return q

    def unsubscribe(self, investigation_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        items = self._queues.get(investigation_id, [])
        self._queues[investigation_id] = [(lp, qq) for lp, qq in items if qq is not q]

    def publish_sync(self, payload: AgentEventPayload) -> None:
        msg = payload.model_dump(mode="json")
        for loop, q in list(self._queues.get(payload.investigation_id, [])):
            try:
                loop.call_soon_threadsafe(q.put_nowait, msg)
            except RuntimeError:
                pass


stream_hub = InvestigationStreamHub()


class ControlledCrashError(RuntimeError):
    """Raised intentionally in Scenario 3 to verify checkpoint durability and resume."""


STEP_ORDER: list[tuple[str, AgentRoleName]] = [
    ("supervisor_plan", "Supervisor"),
    ("topology_analysis", "TopologyAnalyst"),
    ("causal_diagnosis", "CausalDiagnoser"),
    ("adversarial_falsification", "AdversarialFalsifier"),
    ("security_audit", "SecurityAuditor"),
    ("remediation_synthesis", "RemediationArchitect"),
]


def build_context_from_workspace(
    db: Session, workspace: WorkspaceRow, investigation_id: str, llm_mode: str
) -> InvestigationContext:
    png_path = Path(workspace.diagram_path) if workspace.diagram_path else None
    svg_path = Path(workspace.diagram_svg_path) if workspace.diagram_svg_path else None

    vision_fn = llm_router.extract_diagram_vision if llm_mode != "deterministic" else None
    blueprint = parse_diagram(png_path=png_path, svg_path=svg_path, gemini_vision_fn=vision_fn)
    iac = parse_iac_yaml(workspace.iac_yaml)
    policy = parse_policy_yaml(workspace.policy_yaml)

    tel_text = ""
    if workspace.telemetry_path and Path(workspace.telemetry_path).exists():
        tel_text = Path(workspace.telemetry_path).read_text(encoding="utf-8")
    spans, runtime, threats = parse_telemetry_jsonl(tel_text)

    # Save fresh topology snapshot for UI inspection
    snap = TopologySnapshotRow(
        id=f"snap-{uuid.uuid4().hex[:10]}",
        workspace_id=workspace.id,
        blueprint_json=blueprint.model_dump_json(),
        iac_json=iac.model_dump_json(),
        runtime_json=runtime.model_dump_json(),
        policy_json=policy.model_dump_json(),
    )
    db.add(snap)
    db.flush()

    return InvestigationContext(
        investigation_id=investigation_id,
        workspace_id=workspace.id,
        blueprint=blueprint,
        iac=iac,
        runtime=runtime,
        policy=policy,
        spans=spans,
        iac_yaml=workspace.iac_yaml,
        threats=threats,
    )


def _persist_checkpoint(
    db: Session,
    *,
    investigation_id: str,
    step_name: str,
    step_order: int,
    agent_name: AgentRoleName,
    payload: dict[str, Any],
) -> None:
    row = AgentCheckpointRow(
        id=f"cp-{uuid.uuid4().hex[:12]}",
        investigation_id=investigation_id,
        step_name=step_name,
        step_order=step_order,
        agent_name=agent_name,
        status="completed",
        payload_json=json.dumps(payload),
    )
    db.add(row)
    db.flush()


def _hydrate_context_from_checkpoints(
    ctx: InvestigationContext, checkpoints: list[AgentCheckpointRow]
) -> set[str]:
    completed: set[str] = set()
    for cp in checkpoints:
        if cp.status != "completed":
            continue
        data = json.loads(cp.payload_json or "{}")
        completed.add(cp.step_name)
        if cp.step_name == "topology_analysis":
            ctx.drift_report = DriftReport.model_validate(data)
        elif cp.step_name == "causal_diagnosis":
            ctx.causal_report = CausalReport.model_validate(data)
        elif cp.step_name == "adversarial_falsification":
            ctx.confirmed_root_cause = data.get("confirmed_root_cause")
            ctx.assessments = [
                HypothesisAssessment.model_validate(a) for a in data.get("assessments", [])
            ]
            if data.get("baseline_sim"):
                ctx.baseline_sim = SimulationResult.model_validate(data["baseline_sim"])
        elif cp.step_name == "security_audit":
            ctx.security_verdict = data
        elif cp.step_name == "remediation_synthesis":
            if data.get("optimization"):
                ctx.optimization = OptimizationResult.model_validate(data["optimization"])
            if data.get("patched_sim"):
                ctx.patched_sim = SimulationResult.model_validate(data["patched_sim"])
            ctx.unified_diff = data.get("unified_diff", "")
            ctx.patched_iac_yaml = data.get("patched_iac_yaml", "")
    return completed


def execute_investigation(
    db: Session,
    *,
    workspace_id: str,
    actor: str = "system",
    llm_mode: Literal["auto", "gemini", "deterministic"] = "deterministic",
    inject_crash_after_step: str | None = None,
    inject_llm_failure: bool = False,
    existing_investigation_id: str | None = None,
) -> InvestigationRow:
    """Run or resume a durable 6-agent investigation with PROV-AGENT lineage and HITL queue."""
    workspace = db.get(WorkspaceRow, workspace_id)
    if not workspace:
        raise ValueError(f"Workspace '{workspace_id}' not found.")

    if existing_investigation_id:
        inv = db.get(InvestigationRow, existing_investigation_id)
        if not inv:
            raise ValueError(f"Investigation '{existing_investigation_id}' not found.")
        inv.status = "running"
        inv.error_message = None
    else:
        inv = InvestigationRow(
            id=f"inv-{uuid.uuid4().hex[:10]}",
            workspace_id=workspace_id,
            status="running",
            current_step="init",
            llm_mode_used=llm_mode,
        )
        db.add(inv)
        db.flush()

    ctx = build_context_from_workspace(db, workspace, inv.id, llm_mode)
    if inv.llm_telemetry_json:
        try:
            parsed_tel = json.loads(inv.llm_telemetry_json)
            ctx.llm_telemetry = parsed_tel if isinstance(parsed_tel, list) else []
        except Exception:
            ctx.llm_telemetry = []
    existing_cps = list(
        db.execute(
            select(AgentCheckpointRow)
            .where(AgentCheckpointRow.investigation_id == inv.id)
            .order_by(AgentCheckpointRow.step_order.asc())
        ).scalars()
    )
    completed_steps = _hydrate_context_from_checkpoints(ctx, existing_cps)
    reused_steps = sorted(completed_steps)

    prov = ProvAgentTracker(inv.id)
    e_bp = prov.record_entity("blueprint", "Architecture Diagram", {"nodes": len(ctx.blueprint.nodes)})
    e_iac = prov.record_entity("iac", "IaC YAML Manifest", {"nodes": len(ctx.iac.nodes)})
    e_tel = prov.record_entity("telemetry", "Sanitized Telemetry Spans", {"spans": len(ctx.spans), "threats": len(ctx.threats)})
    # Hydrate prior PROV entities/activities if resuming after a crash
    existing_prov = db.get(ProvRecordRow, inv.id)
    if existing_prov:
        try:
            prev_prov = json.loads(existing_prov.prov_json)
            prov.bundle.entities.update(prev_prov.get("entities", {}))
            prov.bundle.activities.update(prev_prov.get("activities", {}))
            prov.bundle.wasGeneratedBy.update(prev_prov.get("wasGeneratedBy", {}))
            prov.bundle.used.update(prev_prov.get("used", {}))
            prov.bundle.wasAttributedTo.update(prev_prov.get("wasAttributedTo", {}))
        except Exception:
            pass

    step_outputs: dict[str, dict[str, Any]] = {}
    for cp in existing_cps:
        step_outputs[cp.step_name] = json.loads(cp.payload_json or "{}")

    try:
        for idx, (step_name, agent_name) in enumerate(STEP_ORDER):
            if step_name in completed_steps:
                stream_hub.publish_sync(
                    AgentEventPayload(
                        investigation_id=inv.id,
                        step_index=idx,
                        agent_name=agent_name,
                        status="resumed",
                        summary=f"Skipped '{step_name}' (loaded verified checkpoint).",
                        data={"reused_checkpoint": True},
                    )
                )
                continue

            inv.current_step = step_name
            db.flush()
            stream_hub.publish_sync(
                AgentEventPayload(
                    investigation_id=inv.id,
                    step_index=idx,
                    agent_name=agent_name,
                    status="started",
                    summary=f"{agent_name} started '{step_name}'.",
                )
            )

            if step_name == "supervisor_plan":
                out = run_supervisor_plan(
                    ctx, llm_mode=llm_mode, force_llm_failure=inject_llm_failure
                )
                e_plan = prov.record_entity("plan", "Investigation DAG Plan")
                prov.record_activity(
                    activity_id="supervisor_plan",
                    agent="Supervisor",
                    label="Initialize Investigation Plan",
                    used_entities=[e_bp, e_iac, e_tel],
                    generated_entities=[e_plan],
                )
            elif step_name == "topology_analysis":
                out = run_topology_analyst(ctx)
                assert ctx.drift_report is not None
                db.add(
                    DriftReportRow(
                        id=f"dr-{uuid.uuid4().hex[:10]}",
                        workspace_id=workspace_id,
                        report_json=ctx.drift_report.model_dump_json(),
                        drift_score=ctx.drift_report.drift_score,
                    )
                )
                e_drift = prov.record_entity("drift_report", "3-Layer Drift Report", {"score": ctx.drift_report.drift_score})
                prov.record_activity(
                    activity_id="topology_analysis",
                    agent="TopologyAnalyst",
                    label="Cross-Modal Graph Diff",
                    used_entities=[e_bp, e_iac, e_tel],
                    generated_entities=[e_drift],
                )
            elif step_name == "causal_diagnosis":
                out = run_causal_diagnoser(ctx)
                assert ctx.causal_report is not None
                e_causal = prov.record_entity("causal_graph", "Lag-Aware Causal Graph", {"primary": ctx.causal_report.primary_root_cause})
                prov.record_activity(
                    activity_id="causal_diagnosis",
                    agent="CausalDiagnoser",
                    label="Spatio-Temporal Root Cause Attribution",
                    used_entities=[e_tel],
                    generated_entities=[e_causal],
                )
            elif step_name == "adversarial_falsification":
                out = run_adversarial_falsifier(ctx)
                e_verdict = prov.record_entity("counterfactual_verdict", "Chaos Twin Falsification Verdict", {"confirmed": ctx.confirmed_root_cause})
                prov.record_activity(
                    activity_id="adversarial_falsification",
                    agent="AdversarialFalsifier",
                    label="Counterfactual Chaos Twin Simulation",
                    used_entities=["faultline:entity/causal_graph", "faultline:entity/drift_report"],
                    generated_entities=[e_verdict],
                )
            elif step_name == "security_audit":
                out = run_security_auditor(ctx)
                e_sec = prov.record_entity("security_verdict", "Security & Policy Audit", {"threats": len(ctx.threats)})
                prov.record_activity(
                    activity_id="security_audit",
                    agent="SecurityAuditor",
                    label="Trust Boundary & Injection Quarantine Check",
                    used_entities=[e_tel, "faultline:entity/counterfactual_verdict"],
                    generated_entities=[e_sec],
                )
            elif step_name == "remediation_synthesis":
                out = run_remediation_architect(
                    ctx, llm_mode=llm_mode, force_llm_failure=inject_llm_failure
                )
                e_patch = prov.record_entity("remediation_patch", "MILP Optimal IaC Patch")
                prov.record_activity(
                    activity_id="remediation_synthesis",
                    agent="RemediationArchitect",
                    label="PuLP MILP Optimization & Twin Proof",
                    used_entities=["faultline:entity/security_verdict", e_iac],
                    generated_entities=[e_patch],
                )
            else:
                out = {}

            step_outputs[step_name] = out
            _persist_checkpoint(
                db,
                investigation_id=inv.id,
                step_name=step_name,
                step_order=idx,
                agent_name=agent_name,
                payload=out,
            )

            # Persist newly generated agent messages
            while ctx.messages:
                msg = ctx.messages.pop(0)
                db.add(
                    AgentMessageRow(
                        id=f"msg-{uuid.uuid4().hex[:10]}",
                        investigation_id=inv.id,
                        sender=msg.sender,
                        recipient=msg.recipient,
                        message_type=msg.message_type,
                        content_json=json.dumps({"summary": msg.summary, "evidence": msg.evidence}),
                    )
                )

            # Persist incremental telemetry & PROV lineage + commit checkpoint durably after every step
            inv.llm_telemetry_json = json.dumps(ctx.llm_telemetry)
            prov_row_step = db.get(ProvRecordRow, inv.id)
            prov_json_step = prov.bundle.model_dump_json()
            if prov_row_step:
                prov_row_step.prov_json = prov_json_step
            else:
                db.add(ProvRecordRow(investigation_id=inv.id, prov_json=prov_json_step))
            db.commit()
            stream_hub.publish_sync(
                AgentEventPayload(
                    investigation_id=inv.id,
                    step_index=idx,
                    agent_name=agent_name,
                    status="completed",
                    summary=f"{agent_name} completed '{step_name}'.",
                    data={"step": step_name},
                )
            )

            if inject_crash_after_step and step_name == inject_crash_after_step:
                raise ControlledCrashError(
                    f"Controlled crash injected immediately after checkpoint '{step_name}'."
                )

        # Finalize investigation, PROV bundle, HITL approval request, and audit event
        remed_out = step_outputs.get("remediation_synthesis", {})
        inv.status = "completed"
        inv.current_step = "completed"
        inv.root_cause_service = ctx.confirmed_root_cause
        top_conf = max(
            (a.counterfactual_fit_score for a in ctx.assessments if a.service == ctx.confirmed_root_cause),
            default=0.85,
        )
        inv.confidence = round(float(top_conf), 4)
        inv.llm_telemetry_json = json.dumps(ctx.llm_telemetry)
        inv.postmortem_markdown = remed_out.get("postmortem_markdown", "")
        inv.summary_json = json.dumps(
            {
                "reused_checkpoints": reused_steps,
                "confirmed_root_cause": ctx.confirmed_root_cause,
                "assessments": [a.model_dump() for a in ctx.assessments],
                "drift_score": ctx.drift_report.drift_score if ctx.drift_report else 0.0,
                "drift_counts": ctx.drift_report.counts_by_category if ctx.drift_report else {},
                "max_retry_amplification": ctx.drift_report.max_retry_amplification if ctx.drift_report else 1.0,
                "lag_trap_avoided": ctx.causal_report.lag_trap_avoided if ctx.causal_report else False,
                "naive_error_count_pick": ctx.causal_report.naive_error_count_pick if ctx.causal_report else None,
                "baseline_min_availability": ctx.baseline_sim.min_availability if ctx.baseline_sim else 1.0,
                "patched_min_availability": ctx.patched_sim.min_availability if ctx.patched_sim else 1.0,
                "baseline_sim": ctx.baseline_sim.model_dump(mode="json") if ctx.baseline_sim else None,
                "patched_sim": ctx.patched_sim.model_dump(mode="json") if ctx.patched_sim else None,
                "optimization": ctx.optimization.model_dump(mode="json") if ctx.optimization else None,
                "security_verdict": ctx.security_verdict,
                "llm_fallback_used": any(t.get("fallback_used") for t in ctx.llm_telemetry),
            }
        )

        # Upsert PROV record
        prov_row = db.get(ProvRecordRow, inv.id)
        prov_json_str = prov.bundle.model_dump_json()
        if prov_row:
            prov_row.prov_json = prov_json_str
        else:
            db.add(ProvRecordRow(investigation_id=inv.id, prov_json=prov_json_str))

        # Queue MILP patch for human approval if actions exist and none is already queued for this investigation
        existing_apr = db.execute(
            select(ApprovalRequestRow).where(ApprovalRequestRow.investigation_id == inv.id).limit(1)
        ).scalar_one_or_none()
        if ctx.optimization and ctx.optimization.selected_actions and not existing_apr:
            approval = ApprovalRequestRow(
                id=f"apr-{uuid.uuid4().hex[:10]}",
                workspace_id=workspace_id,
                investigation_id=inv.id,
                status="pending",
                title=(
                    f"Remediate '{ctx.confirmed_root_cause}' "
                    f"({len(ctx.optimization.selected_actions)} MILP actions, cost={ctx.optimization.total_cost})"
                ),
                rationale=(
                    f"Chaos Twin availability improves {ctx.baseline_sim.min_availability:.1%} -> "
                    f"{ctx.patched_sim.min_availability:.1%}; retry storm reduced from "
                    f"{ctx.drift_report.max_retry_amplification if ctx.drift_report else 1.0}x to "
                    f"{ctx.optimization.projected_retry_amplification}x."
                ),
                unified_diff=ctx.unified_diff,
                patched_iac_yaml=ctx.patched_iac_yaml,
                previous_iac_yaml=ctx.iac_yaml,
                optimization_json=ctx.optimization.model_dump_json(),
            )
            db.add(approval)

        append_audit_event(
            db,
            actor=actor,
            action="investigation.completed",
            resource=f"investigation:{inv.id}",
            workspace_id=workspace_id,
            details={
                "root_cause": ctx.confirmed_root_cause,
                "reused_checkpoints": reused_steps,
                "llm_mode": llm_mode,
            },
        )
        db.commit()
        return inv

    except ControlledCrashError as exc:
        inv.status = "paused_on_error"
        inv.error_message = str(exc)
        append_audit_event(
            db,
            actor=actor,
            action="investigation.paused_on_crash",
            resource=f"investigation:{inv.id}",
            workspace_id=workspace_id,
            details={"failed_after": inject_crash_after_step, "error": str(exc)},
        )
        db.commit()
        stream_hub.publish_sync(
            AgentEventPayload(
                investigation_id=inv.id,
                step_index=len(completed_steps),
                agent_name="Supervisor",
                status="paused",
                summary=str(exc),
                data={"recoverable": True},
            )
        )
        return inv
