"""Tests for multimodal PNG/SVG diagram parsing, IaC YAML, telemetry spans, and deduplication."""

from pathlib import Path

from faultline.ingestion.diagram_parser import detect_png_bounding_boxes, parse_diagram
from faultline.ingestion.iac_parser import parse_iac_yaml
from faultline.ingestion.policy_parser import parse_policy_yaml
from faultline.ingestion.telemetry_parser import parse_telemetry_jsonl
from faultline.seeds.generator import materialize_scenario_files


def test_png_opencv_and_svg_diagram_extraction(tmp_path: Path):
    mats = materialize_scenario_files(tmp_path / "seeds")
    s1 = mats["kestrel_cascade"]

    boxes = detect_png_bounding_boxes(Path(s1["png_path"]))
    assert len(boxes) >= 5, f"Expected OpenCV to detect service boxes, found {len(boxes)}"

    bp_fused = parse_diagram(png_path=Path(s1["png_path"]), svg_path=Path(s1["svg_path"]))
    assert len(bp_fused.nodes) == 6
    assert len(bp_fused.edges) == 5
    assert "opencv" in bp_fused.extraction_method

    # Raw PNG-only geometric fallback without SVG
    bp_png_only = parse_diagram(png_path=Path(s1["png_path"]), svg_path=None)
    assert len(bp_png_only.nodes) >= 5
    assert all(n.bbox is not None for n in bp_png_only.nodes)


def test_iac_and_policy_parsing(tmp_path: Path):
    mats = materialize_scenario_files(tmp_path / "seeds")
    s1 = mats["kestrel_cascade"]

    iac = parse_iac_yaml(s1["iac_yaml"])
    assert len(iac.nodes) == 5
    vault = next(n for n in iac.nodes if n.id == "vault-ledger-db")
    assert vault.replicas == 1
    assert vault.zone.value == "vault"

    pol = parse_policy_yaml(s1["policy_yaml"])
    assert pol.slo_target_availability == 0.99
    assert pol.max_retry_amplification == 4.0


def test_telemetry_deduplication_and_malformed_lines():
    raw = "\n".join(
        [
            '{"trace_id":"t1","span_id":"dup-1","service":"edge-gateway","timestamp_ms":1000,"duration_ms":20,"status_code":200}',
            '{"trace_id":"t1","span_id":"dup-1","service":"edge-gateway","timestamp_ms":1000,"duration_ms":20,"status_code":200}',
            "{malformed json line",
            '{"trace_id":"t1","span_id":"sp-2","service":"vault-ledger-db","timestamp_ms":1200,"duration_ms":900,"status_code":503,"is_error":true}',
        ]
    )
    spans, graph, threats = parse_telemetry_jsonl(raw)
    assert len(spans) == 2
    assert len(threats) == 0
    assert any("Malformed JSON" in w for w in graph.warnings)
    assert {n.id for n in graph.nodes} == {"edge-gateway", "vault-ledger-db"}
