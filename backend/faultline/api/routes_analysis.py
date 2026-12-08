"""Analytical engine routes: Drift, Causal RCA, Chaos Twin simulation, and PuLP MILP."""

import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from faultline.security.auth import ActorContext, require_role, resolve_actor

from faultline.engine.causal import run_causal_rca
from faultline.engine.drift import analyze_drift
from faultline.engine.optimizer import generate_candidate_remediations, optimize_remediations
from faultline.engine.simulator import simulate_chaos_twin
from faultline.ingestion.diagram_parser import parse_diagram
from faultline.ingestion.iac_parser import parse_iac_yaml
from faultline.ingestion.policy_parser import parse_policy_yaml
from faultline.ingestion.telemetry_parser import parse_telemetry_jsonl
from faultline.models.db import DriftReportRow, WorkspaceRow, get_db
from faultline.models.schemas import FaultInjectionRequest

router = APIRouter(prefix="/api/workspaces/{workspace_id}", tags=["analysis"])


def _load_workspace_context(db: Session, workspace_id: str):
    ws = db.get(WorkspaceRow, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail=f"Workspace '{workspace_id}' not found.")
    png = Path(ws.diagram_path) if ws.diagram_path else None
    svg = Path(ws.diagram_svg_path) if ws.diagram_svg_path else None
    bp = parse_diagram(png_path=png, svg_path=svg)
    iac = parse_iac_yaml(ws.iac_yaml)
    pol = parse_policy_yaml(ws.policy_yaml)
    tel_text = (
        Path(ws.telemetry_path).read_text(encoding="utf-8")
        if ws.telemetry_path and Path(ws.telemetry_path).exists()
        else ""
    )
    spans, rt, threats = parse_telemetry_jsonl(tel_text)
    drift = analyze_drift(workspace_id=ws.id, blueprint=bp, iac=iac, runtime=rt, policy=pol)
    return ws, bp, iac, rt, pol, spans, threats, drift


@router.post("/drift")
def compute_workspace_drift(
    workspace_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    require_role(actor, "operator")
    _, _, _, _, _, _, _, drift = _load_workspace_context(db, workspace_id)
    db.add(
        DriftReportRow(
            id=f"dr-{uuid.uuid4().hex[:10]}",
            workspace_id=workspace_id,
            report_json=drift.model_dump_json(),
            drift_score=drift.drift_score,
        )
    )
    db.commit()
    return drift.model_dump(mode="json")


@router.post("/causal")
def compute_causal_rca(
    workspace_id: str,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    require_role(actor, "viewer")
    _, _, _, _, _, spans, _, drift = _load_workspace_context(db, workspace_id)
    causal = run_causal_rca(workspace_id=workspace_id, spans=spans, edges=drift.merged_edges)
    return causal.model_dump(mode="json")


@router.post("/simulate")
def run_chaos_simulation(
    workspace_id: str,
    body: FaultInjectionRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    require_role(actor, "viewer")
    _, _, _, _, pol, _, _, drift = _load_workspace_context(db, workspace_id)
    node_ids = {n.id for n in drift.merged_nodes}
    if body.target_service not in node_ids:
        raise HTTPException(
            status_code=400,
            detail=f"Target service '{body.target_service}' not found in workspace topology {sorted(node_ids)}.",
        )
    sim = simulate_chaos_twin(
        scenario_label=f"interactive_{workspace_id}",
        nodes=drift.merged_nodes,
        edges=drift.merged_edges,
        policy=pol,
        request=body,
    )
    return sim.model_dump(mode="json")


class OptimizeRequest(BaseModel):
    root_cause_service: str | None = None
    baseline_availability: float = 0.25
    baseline_p99_latency_ms: float = 1500.0


@router.post("/optimize")
def run_milp_optimization(
    workspace_id: str,
    body: OptimizeRequest,
    db: Session = Depends(get_db),
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    require_role(actor, "viewer")
    _, _, _, _, pol, spans, _, drift = _load_workspace_context(db, workspace_id)
    rc = body.root_cause_service
    if not rc:
        causal = run_causal_rca(workspace_id=workspace_id, spans=spans, edges=drift.merged_edges)
        rc = causal.primary_root_cause
    candidates = generate_candidate_remediations(
        drift_report=drift,
        nodes=drift.merged_nodes,
        root_cause_service=rc,
        baseline_availability=body.baseline_availability,
        baseline_p99_latency_ms=body.baseline_p99_latency_ms,
    )
    opt = optimize_remediations(
        candidates=candidates,
        baseline_availability=body.baseline_availability,
        baseline_p99_latency_ms=body.baseline_p99_latency_ms,
        baseline_retry_amplification=drift.max_retry_amplification,
        trust_violation_count=drift.counts_by_category.get("trust_boundary_violation", 0),
        policy=pol,
    )
    return opt.model_dump(mode="json")
