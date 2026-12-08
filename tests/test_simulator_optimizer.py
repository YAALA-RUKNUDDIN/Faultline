"""Tests for Chaos Twin counterfactual simulation and PuLP MILP remediation optimizer."""

from pathlib import Path

from faultline.engine.drift import analyze_drift
from faultline.engine.optimizer import (
    apply_remediations_to_yaml,
    generate_candidate_remediations,
    optimize_remediations,
)
from faultline.engine.simulator import score_counterfactual_fit, simulate_chaos_twin
from faultline.ingestion.diagram_parser import parse_diagram
from faultline.ingestion.iac_parser import parse_iac_yaml
from faultline.ingestion.policy_parser import parse_policy_yaml
from faultline.ingestion.telemetry_parser import parse_telemetry_jsonl
from faultline.models.schemas import FaultInjectionRequest
from faultline.seeds.generator import materialize_scenario_files


def test_chaos_twin_and_milp_optimal_remediation(tmp_path: Path):
    mats = materialize_scenario_files(tmp_path / "seeds")
    s1 = mats["kestrel_cascade"]
    bp = parse_diagram(png_path=Path(s1["png_path"]), svg_path=Path(s1["svg_path"]))
    iac = parse_iac_yaml(s1["iac_yaml"])
    pol = parse_policy_yaml(s1["policy_yaml"])
    _, rt, _ = parse_telemetry_jsonl(Path(s1["telemetry_path"]).read_text(encoding="utf-8"))

    drift_before = analyze_drift(workspace_id="ws-test", blueprint=bp, iac=iac, runtime=rt, policy=pol)
    sim_before = simulate_chaos_twin(
        scenario_label="before",
        nodes=drift_before.merged_nodes,
        edges=drift_before.merged_edges,
        policy=pol,
        request=FaultInjectionRequest(target_service="vault-ledger-db", fault_type="pool_exhaustion"),
    )
    assert sim_before.slo_breached is True
    assert sim_before.min_availability < 0.50

    cands = generate_candidate_remediations(
        drift_report=drift_before,
        nodes=drift_before.merged_nodes,
        root_cause_service="vault-ledger-db",
        baseline_availability=sim_before.min_availability,
        baseline_p99_latency_ms=sim_before.peak_p99_latency_ms,
    )
    opt = optimize_remediations(
        candidates=cands,
        baseline_availability=sim_before.min_availability,
        baseline_p99_latency_ms=sim_before.peak_p99_latency_ms,
        baseline_retry_amplification=drift_before.max_retry_amplification,
        trust_violation_count=drift_before.counts_by_category.get("trust_boundary_violation", 0),
        policy=pol,
    )
    assert opt.status == "Optimal"
    assert opt.total_cost <= pol.max_remediation_budget
    assert opt.projected_retry_amplification <= pol.max_retry_amplification

    patched_yaml = apply_remediations_to_yaml(s1["iac_yaml"], opt.selected_actions)
    iac_after = parse_iac_yaml(patched_yaml)
    drift_after = analyze_drift(workspace_id="ws-test", blueprint=bp, iac=iac_after, runtime=rt, policy=pol)
    assert drift_after.drift_score < drift_before.drift_score
    assert drift_after.max_retry_amplification <= pol.max_retry_amplification
    assert drift_after.counts_by_category.get("trust_boundary_violation", 0) == 0


def test_counterfactual_fit_prefers_true_origin(tmp_path: Path):
    mats = materialize_scenario_files(tmp_path / "seeds")
    s1 = mats["kestrel_cascade"]
    bp = parse_diagram(png_path=Path(s1["png_path"]), svg_path=Path(s1["svg_path"]))
    iac = parse_iac_yaml(s1["iac_yaml"])
    pol = parse_policy_yaml(s1["policy_yaml"])
    spans, rt, _ = parse_telemetry_jsonl(Path(s1["telemetry_path"]).read_text(encoding="utf-8"))
    drift = analyze_drift(workspace_id="ws-test", blueprint=bp, iac=iac, runtime=rt, policy=pol)

    from faultline.engine.causal import run_causal_rca

    causal = run_causal_rca(workspace_id="ws-test", spans=spans, edges=drift.merged_edges)
    obs_order = [
        c.service
        for c in sorted(
            [m for m in causal.ranked_candidates if m.error_count > 0],
            key=lambda m: m.first_error_ms or 10**12,
        )
    ]

    sim_true = simulate_chaos_twin(
        scenario_label="true",
        nodes=drift.merged_nodes,
        edges=drift.merged_edges,
        policy=pol,
        request=FaultInjectionRequest(target_service="vault-ledger-db", fault_type="pool_exhaustion"),
    )
    sim_false = simulate_chaos_twin(
        scenario_label="false",
        nodes=drift.merged_nodes,
        edges=drift.merged_edges,
        policy=pol,
        request=FaultInjectionRequest(target_service="edge-gateway", fault_type="latency_spike"),
    )

    fit_true, onset_true = score_counterfactual_fit(
        observed_series=causal.observed_error_series,
        observed_onset_order=obs_order,
        sim_result=sim_true,
    )
    fit_false, onset_false = score_counterfactual_fit(
        observed_series=causal.observed_error_series,
        observed_onset_order=obs_order,
        sim_result=sim_false,
    )
    assert fit_true > fit_false
    assert onset_true > onset_false
