"""Canonical Pydantic v2 domain schemas for FAULTLINE."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class LayerType(str, Enum):
    BLUEPRINT = "blueprint"
    IAC = "iac"
    RUNTIME = "runtime"


class TrustZone(str, Enum):
    PUBLIC = "public"
    DMZ = "dmz"
    CORE = "core"
    VAULT = "vault"
    EXTERNAL = "external"


class DriftCategory(str, Enum):
    SHADOW_DEPENDENCY = "shadow_dependency"
    PHANTOM_COMPONENT = "phantom_component"
    TRUST_BOUNDARY_VIOLATION = "trust_boundary_violation"
    RETRY_AMPLIFICATION = "retry_amplification"
    TIMEOUT_INVERSION = "timeout_inversion"
    SINGLE_POINT_OF_FAILURE = "single_point_of_failure"


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class BoundingBox(BaseModel):
    x: int
    y: int
    width: int
    height: int


class ServiceNode(BaseModel):
    id: str
    label: str
    zone: TrustZone = TrustZone.CORE
    replicas: int = 2
    timeout_ms: int = 1200
    retries: int = 1
    circuit_breaker: bool = False
    connection_pool: int = 40
    capacity_rps: float = 500.0
    layer_sources: list[LayerType] = Field(default_factory=list)
    bbox: BoundingBox | None = None
    confidence: float = 1.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class DependencyEdge(BaseModel):
    source: str
    target: str
    protocol: str = "grpc"
    timeout_ms: int | None = None
    retries: int | None = None
    call_count: int = 0
    error_count: int = 0
    p99_latency_ms: float = 0.0
    layer_sources: list[LayerType] = Field(default_factory=list)
    confidence: float = 1.0


class TopologyGraph(BaseModel):
    layer: LayerType
    nodes: list[ServiceNode] = Field(default_factory=list)
    edges: list[DependencyEdge] = Field(default_factory=list)
    extraction_method: str = "deterministic"
    warnings: list[str] = Field(default_factory=list)


class SecurityThreatFinding(BaseModel):
    id: str
    source_type: str
    location: str
    pattern_name: str
    severity: Severity
    quarantined_excerpt: str
    sanitized_action: str = "quarantined_and_redacted"


class TelemetrySpan(BaseModel):
    trace_id: str
    span_id: str
    parent_span_id: str | None = None
    service: str
    target_service: str | None = None
    timestamp_ms: int
    duration_ms: float
    status_code: int = 200
    is_error: bool = False
    retry_attempt: int = 0
    pool_utilization: float = 0.15
    log_message: str = ""
    sanitized: bool = False


class PolicyRule(BaseModel):
    slo_target_availability: float = 0.99
    max_p99_latency_ms: float = 450.0
    max_retry_amplification: float = 4.0
    min_critical_replicas: int = 2
    forbidden_zone_transitions: list[tuple[TrustZone, TrustZone]] = Field(
        default_factory=lambda: [
            (TrustZone.PUBLIC, TrustZone.VAULT),
            (TrustZone.DMZ, TrustZone.VAULT),
        ]
    )
    require_human_approval_for_zones: list[TrustZone] = Field(
        default_factory=lambda: [TrustZone.CORE, TrustZone.VAULT]
    )
    max_remediation_budget: float = 100.0


class DriftFinding(BaseModel):
    id: str
    category: DriftCategory
    severity: Severity
    title: str
    description: str
    affected_nodes: list[str] = Field(default_factory=list)
    affected_edges: list[str] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)


class DriftReport(BaseModel):
    workspace_id: str
    findings: list[DriftFinding] = Field(default_factory=list)
    counts_by_category: dict[str, int] = Field(default_factory=dict)
    max_retry_amplification: float = 1.0
    articulation_points: list[str] = Field(default_factory=list)
    betweenness_centrality: dict[str, float] = Field(default_factory=dict)
    drift_score: float = 0.0
    merged_nodes: list[ServiceNode] = Field(default_factory=list)
    merged_edges: list[DependencyEdge] = Field(default_factory=list)


class CausalNodeMetric(BaseModel):
    service: str
    onset_tick: int | None
    first_error_ms: int | None
    error_count: int
    total_spans: int
    error_rate: float
    p99_latency_ms: float
    peak_pool_utilization: float
    root_cause_score: float
    role: Literal["root_cause", "propagator", "symptom_hub", "healthy"]


class CausalEdge(BaseModel):
    source: str
    target: str
    lag_ms: float
    causal_weight: float
    temporal_valid: bool


class CausalReport(BaseModel):
    workspace_id: str
    ranked_candidates: list[CausalNodeMetric] = Field(default_factory=list)
    causal_edges: list[CausalEdge] = Field(default_factory=list)
    primary_root_cause: str | None = None
    naive_error_count_pick: str | None = None
    lag_trap_avoided: bool = False
    observed_error_series: dict[str, list[float]] = Field(default_factory=dict)


class FaultInjectionRequest(BaseModel):
    target_service: str
    fault_type: Literal[
        "pool_exhaustion",
        "latency_spike",
        "packet_drop",
        "node_crash",
        "retry_storm",
    ] = "pool_exhaustion"
    severity: float = Field(default=0.85, ge=0.1, le=1.0)
    start_tick: int = Field(default=3, ge=0, le=20)
    duration_ticks: int = Field(default=18, ge=1, le=30)
    total_ticks: int = Field(default=30, ge=10, le=60)
    load_multiplier: float = Field(default=1.0, ge=0.5, le=4.0)


class SimulationTickPoint(BaseModel):
    tick: int
    availability: float
    p99_latency_ms: float
    total_error_rate: float
    retry_amplification_observed: float
    service_errors: dict[str, float] = Field(default_factory=dict)


class SimulationResult(BaseModel):
    scenario_label: str
    request: FaultInjectionRequest
    timeline: list[SimulationTickPoint] = Field(default_factory=list)
    min_availability: float
    mean_availability: float
    peak_p99_latency_ms: float
    first_affected_service: str | None = None
    cascaded_services: list[str] = Field(default_factory=list)
    slo_breached: bool = False


class CandidateRemediation(BaseModel):
    id: str
    action_type: Literal[
        "enable_circuit_breaker",
        "rebalance_timeout",
        "cap_retries",
        "scale_connection_pool",
        "scale_replicas",
        "block_shadow_edge",
    ]
    target_service: str
    target_edge: str | None = None
    description: str
    cost: float
    slo_gain: float
    latency_reduction_ms: float
    retry_reduction_factor: float
    fixes_trust_violation: bool = False
    fixes_spof: bool = False
    yaml_mutations: dict[str, Any] = Field(default_factory=dict)


class OptimizationResult(BaseModel):
    status: str
    selected_actions: list[CandidateRemediation] = Field(default_factory=list)
    total_cost: float
    projected_availability: float
    projected_p99_latency_ms: float
    projected_retry_amplification: float
    remaining_trust_violations: int
    solver_name: str = "PuLP_CBC_MILP"


class HypothesisAssessment(BaseModel):
    service: str
    proposed_fault_type: str
    initial_confidence: float
    counterfactual_fit_score: float
    onset_order_match: float
    verdict: Literal["confirmed", "refuted", "inconclusive"]
    rationale: str


class AgentEventPayload(BaseModel):
    investigation_id: str
    step_index: int
    agent_name: str
    status: Literal["started", "completed", "refuted", "paused", "failed", "resumed"]
    summary: str
    timestamp: datetime = Field(default_factory=utc_now)
    data: dict[str, Any] = Field(default_factory=dict)


class ProvBundle(BaseModel):
    investigation_id: str
    prefixes: dict[str, str] = Field(
        default_factory=lambda: {
            "prov": "http://www.w3.org/ns/prov#",
            "faultline": "https://faultline.local/ns/prov#",
        }
    )
    agents: dict[str, dict[str, Any]] = Field(default_factory=dict)
    activities: dict[str, dict[str, Any]] = Field(default_factory=dict)
    entities: dict[str, dict[str, Any]] = Field(default_factory=dict)
    wasGeneratedBy: dict[str, dict[str, str]] = Field(default_factory=dict)
    used: dict[str, dict[str, str]] = Field(default_factory=dict)
    wasAttributedTo: dict[str, dict[str, str]] = Field(default_factory=dict)
