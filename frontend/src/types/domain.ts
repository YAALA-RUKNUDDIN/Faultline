export interface WorkspaceSummary {
  id: string;
  name: string;
  scenario_key: string;
  description: string;
  latest_drift_score: number;
  has_png_diagram: boolean;
  has_svg_diagram: boolean;
}

export interface BoundingBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface ServiceNode {
  id: string;
  label: string;
  zone: string;
  replicas: number;
  timeout_ms: number;
  retries: number;
  circuit_breaker: boolean;
  connection_pool: number;
  capacity_rps: number;
  layer_sources: string[];
  bbox?: BoundingBox | null;
  confidence: number;
  metadata?: Record<string, unknown>;
}

export interface DependencyEdge {
  source: string;
  target: string;
  protocol: string;
  timeout_ms?: number | null;
  retries?: number | null;
  call_count: number;
  error_count: number;
  p99_latency_ms: number;
  layer_sources: string[];
}

export interface TopologyGraph {
  layer: string;
  nodes: ServiceNode[];
  edges: DependencyEdge[];
  extraction_method: string;
  warnings: string[];
}

export interface DriftFinding {
  id: string;
  category: string;
  severity: 'critical' | 'high' | 'medium' | 'low';
  title: string;
  description: string;
  affected_nodes: string[];
  affected_edges: string[];
  evidence: Record<string, unknown>;
}

export interface DriftReport {
  workspace_id: string;
  findings: DriftFinding[];
  counts_by_category: Record<string, number>;
  max_retry_amplification: number;
  articulation_points: string[];
  betweenness_centrality: Record<string, number>;
  drift_score: number;
  merged_nodes: ServiceNode[];
  merged_edges: DependencyEdge[];
}

export interface SecurityThreatFinding {
  id: string;
  source_type: string;
  location: string;
  pattern_name: string;
  severity: string;
  quarantined_excerpt: string;
  sanitized_action: string;
}

export interface TelemetrySpanSample {
  trace_id: string;
  span_id: string;
  service: string;
  target_service?: string | null;
  timestamp_ms: number;
  duration_ms: number;
  status_code: number;
  is_error: boolean;
  log_message: string;
  sanitized: boolean;
}

export interface WorkspaceDetail {
  id: string;
  name: string;
  scenario_key: string;
  description: string;
  iac_yaml: string;
  policy_yaml: string;
  diagram_png_url?: string | null;
  diagram_svg_url?: string | null;
  topology: {
    blueprint: TopologyGraph;
    iac: TopologyGraph;
    runtime: TopologyGraph;
    policy: Record<string, unknown>;
  };
  drift_report: DriftReport | null;
  threats: SecurityThreatFinding[];
  telemetry_sample: TelemetrySpanSample[];
  artifacts: Array<{ id: string; artifact_type: string; filename: string; sha256: string }>;
}

export interface SimulationTickPoint {
  tick: number;
  availability: number;
  p99_latency_ms: number;
  total_error_rate: number;
  retry_amplification_observed: number;
  service_errors: Record<string, number>;
}

export interface SimulationResult {
  scenario_label: string;
  request: {
    target_service: string;
    fault_type: string;
    severity: number;
    start_tick: number;
    duration_ticks: number;
    total_ticks: number;
    load_multiplier: number;
  };
  timeline: SimulationTickPoint[];
  min_availability: number;
  mean_availability: number;
  peak_p99_latency_ms: number;
  first_affected_service: string | null;
  cascaded_services: string[];
  slo_breached: boolean;
}

export interface HypothesisAssessment {
  service: string;
  proposed_fault_type: string;
  initial_confidence: number;
  counterfactual_fit_score: number;
  onset_order_match: number;
  verdict: 'confirmed' | 'refuted' | 'inconclusive';
  rationale: string;
}

export interface InvestigationRecord {
  id: string;
  workspace_id: string;
  status: string;
  current_step: string;
  llm_mode_used: string;
  llm_telemetry: Array<Record<string, unknown>>;
  root_cause_service: string | null;
  confidence: number;
  summary: {
    reused_checkpoints?: string[];
    confirmed_root_cause?: string;
    assessments?: HypothesisAssessment[];
    drift_score?: number;
    max_retry_amplification?: number;
    lag_trap_avoided?: boolean;
    naive_error_count_pick?: string;
    baseline_min_availability?: number;
    patched_min_availability?: number;
    baseline_sim?: SimulationResult | null;
    patched_sim?: SimulationResult | null;
    optimization?: {
      status: string;
      total_cost: number;
      projected_availability: number;
      projected_p99_latency_ms: number;
      projected_retry_amplification: number;
      selected_actions: Array<{ id: string; action_type: string; target_service: string; description: string; cost: number }>;
    };
    security_verdict?: {
      quarantined_prompt_injections: number;
      trust_boundary_violations: number;
      requires_human_approval: boolean;
      policy_status: string;
    };
    llm_fallback_used?: boolean;
  };
  postmortem_markdown: string;
  error_message: string | null;
  created_at: string | null;
  checkpoints: Array<{
    id: string;
    step_name: string;
    step_order: number;
    agent_name: string;
    status: string;
    created_at: string | null;
  }>;
  messages: Array<{
    id: string;
    sender: string;
    recipient: string;
    message_type: string;
    content: { summary: string; evidence: Record<string, unknown> };
  }>;
  provenance: Record<string, unknown> | null;
}

export interface ApprovalRecord {
  id: string;
  workspace_id: string;
  investigation_id: string | null;
  status: 'pending' | 'applied' | 'rejected';
  title: string;
  rationale: string;
  unified_diff: string;
  optimization: {
    status?: string;
    total_cost?: number;
    projected_availability?: number;
    projected_retry_amplification?: number;
    selected_actions?: Array<{ id: string; description: string; cost: number }>;
  };
  reviewer: string | null;
  review_note: string | null;
  created_at: string | null;
  decided_at: string | null;
}

export interface BenchmarkSummary {
  total_cases: number;
  faultline_accuracy: number;
  naive_error_count_accuracy: number;
  single_pass_heuristic_accuracy: number;
  faultline_hits: number;
  naive_hits: number;
  heuristic_hits: number;
  injection_block_rate: number;
  injections_blocked: number;
  injections_total: number;
  milp_optimal_rate: number;
  mean_pipeline_latency_ms: number;
  cases: Array<{
    case_id: string;
    ground_truth: string;
    naive_pick: string | null;
    naive_correct: boolean;
    heuristic_pick: string | null;
    heuristic_correct: boolean;
    faultline_pick: string | null;
    faultline_correct: boolean;
    threats_quarantined: number;
    drift_findings: number;
    latency_ms: number;
  }>;
}
