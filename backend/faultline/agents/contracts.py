"""Typed agent contracts, tool permission boundaries, and shared investigation state."""

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from faultline.models.schemas import (
    CausalReport,
    DriftReport,
    HypothesisAssessment,
    OptimizationResult,
    PolicyRule,
    SecurityThreatFinding,
    SimulationResult,
    TelemetrySpan,
    TopologyGraph,
)

AgentRoleName = Literal[
    "Supervisor",
    "TopologyAnalyst",
    "CausalDiagnoser",
    "AdversarialFalsifier",
    "SecurityAuditor",
    "RemediationArchitect",
]


@dataclass(frozen=True)
class AgentPermissionSpec:
    role: AgentRoleName
    allowed_tools: tuple[str, ...]
    can_modify_iac_directly: bool = False
    description: str = ""


AGENT_PERMISSIONS: dict[AgentRoleName, AgentPermissionSpec] = {
    "Supervisor": AgentPermissionSpec(
        role="Supervisor",
        allowed_tools=("plan_dag", "route_agents", "compile_postmortem"),
        description="Coordinates DAG execution, budgets, and checkpoint recovery.",
    ),
    "TopologyAnalyst": AgentPermissionSpec(
        role="TopologyAnalyst",
        allowed_tools=("parse_diagram", "parse_iac", "analyze_drift", "networkx_centrality"),
        description="Computes 3-layer drift across Blueprint, IaC, and Runtime graphs.",
    ),
    "CausalDiagnoser": AgentPermissionSpec(
        role="CausalDiagnoser",
        allowed_tools=("run_causal_rca", "compute_onset_lags"),
        description="Builds lag-aware causal graph and ranks root-cause hypotheses.",
    ),
    "AdversarialFalsifier": AgentPermissionSpec(
        role="AdversarialFalsifier",
        allowed_tools=("simulate_chaos_twin", "score_counterfactual_fit"),
        description="Runs counterfactual simulations to refute symptom hubs and confirm origin.",
    ),
    "SecurityAuditor": AgentPermissionSpec(
        role="SecurityAuditor",
        allowed_tools=("inspect_sanitization_threats", "check_trust_boundaries", "gate_approval"),
        description="Enforces policy compliance, injection quarantine, and HITL gating.",
    ),
    "RemediationArchitect": AgentPermissionSpec(
        role="RemediationArchitect",
        allowed_tools=("optimize_milp", "generate_yaml_diff", "verify_patched_twin"),
        can_modify_iac_directly=False,  # Must submit to ApprovalQueue; never applies unapproved patches
        description="Synthesizes MILP-optimal YAML patch and proves recovery via Chaos Twin.",
    ),
}


class TypedAgentMessage(BaseModel):
    sender: AgentRoleName
    recipient: AgentRoleName
    message_type: str
    summary: str
    evidence: dict[str, Any] = Field(default_factory=dict)


@dataclass
class InvestigationContext:
    investigation_id: str
    workspace_id: str
    blueprint: TopologyGraph
    iac: TopologyGraph
    runtime: TopologyGraph
    policy: PolicyRule
    spans: list[TelemetrySpan]
    iac_yaml: str
    threats: list[SecurityThreatFinding] = field(default_factory=list)
    drift_report: DriftReport | None = None
    causal_report: CausalReport | None = None
    assessments: list[HypothesisAssessment] = field(default_factory=list)
    confirmed_root_cause: str | None = None
    baseline_sim: SimulationResult | None = None
    patched_sim: SimulationResult | None = None
    optimization: OptimizationResult | None = None
    patched_iac_yaml: str = ""
    unified_diff: str = ""
    security_verdict: dict[str, Any] = field(default_factory=dict)
    llm_telemetry: list[dict[str, Any]] = field(default_factory=list)
    messages: list[TypedAgentMessage] = field(default_factory=list)
