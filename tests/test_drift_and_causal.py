"""Tests for 3-layer drift detection (all 6 categories) and lag-aware causal RCA."""

from pathlib import Path

from faultline.engine.causal import run_causal_rca
from faultline.engine.drift import analyze_drift
from faultline.ingestion.diagram_parser import parse_diagram
from faultline.ingestion.iac_parser import parse_iac_yaml
from faultline.ingestion.policy_parser import parse_policy_yaml
from faultline.ingestion.telemetry_parser import parse_telemetry_jsonl
from faultline.seeds.generator import materialize_scenario_files


def test_all_six_drift_categories_detected(tmp_path: Path):
    mats = materialize_scenario_files(tmp_path / "seeds")
    s1 = mats["kestrel_cascade"]
    bp = parse_diagram(png_path=Path(s1["png_path"]), svg_path=Path(s1["svg_path"]))
    iac = parse_iac_yaml(s1["iac_yaml"])
    pol = parse_policy_yaml(s1["policy_yaml"])
    _, rt, _ = parse_telemetry_jsonl(Path(s1["telemetry_path"]).read_text(encoding="utf-8"))

    drift = analyze_drift(
        workspace_id="ws-test",
        blueprint=bp,
        iac=iac,
        runtime=rt,
        policy=pol,
    )
    expected_categories = {
        "phantom_component",
        "shadow_dependency",
        "trust_boundary_violation",
        "timeout_inversion",
        "retry_amplification",
        "single_point_of_failure",
    }
    assert expected_categories.issubset(set(drift.counts_by_category.keys()))
    assert drift.max_retry_amplification == 64.0
    assert "settlement-api" in drift.articulation_points
    assert drift.drift_score > 60.0


def test_lag_aware_causal_avoids_gateway_symptom_trap(tmp_path: Path):
    mats = materialize_scenario_files(tmp_path / "seeds")
    s1 = mats["kestrel_cascade"]
    bp = parse_diagram(png_path=Path(s1["png_path"]), svg_path=Path(s1["svg_path"]))
    iac = parse_iac_yaml(s1["iac_yaml"])
    pol = parse_policy_yaml(s1["policy_yaml"])
    spans, rt, _ = parse_telemetry_jsonl(Path(s1["telemetry_path"]).read_text(encoding="utf-8"))

    drift = analyze_drift(workspace_id="ws-test", blueprint=bp, iac=iac, runtime=rt, policy=pol)
    causal = run_causal_rca(workspace_id="ws-test", spans=spans, edges=drift.merged_edges)

    assert causal.primary_root_cause == "vault-ledger-db"
    assert causal.naive_error_count_pick == "edge-gateway"
    assert causal.lag_trap_avoided is True
