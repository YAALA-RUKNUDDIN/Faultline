"""End-to-end tests for all 3 mandatory demonstration scenarios."""

from pathlib import Path


def test_mandatory_scenario_1_complete_intelligent_workflow(api_client, isolated_env):
    # 1. Inspect initial workspace & drift
    ws_before = api_client.get("/api/workspaces/ws-kestrel-cascade").json()
    drift_before = ws_before["drift_report"]["drift_score"]
    assert drift_before > 60.0

    # 2. Run 6-agent investigation
    inv = api_client.post(
        "/api/workspaces/ws-kestrel-cascade/investigate",
        json={"llm_mode": "deterministic"},
    ).json()
    assert inv["status"] == "completed"
    assert inv["root_cause_service"] == "vault-ledger-db"
    assert inv["summary"]["lag_trap_avoided"] is True
    assert inv["summary"]["naive_error_count_pick"] == "edge-gateway"
    assert inv["summary"]["patched_min_availability"] > inv["summary"]["baseline_min_availability"]
    assert inv["provenance"] is not None
    assert "faultline:agent/AdversarialFalsifier" in inv["provenance"]["agents"]

    # 3. Approve queued MILP remediation patch -> verifies drift drops + outbound webhook fires + audit chain valid
    approvals = api_client.get("/api/workspaces/ws-kestrel-cascade/approvals").json()
    pending = [a for a in approvals if a["status"] == "pending"]
    assert len(pending) == 1

    decision = api_client.post(
        f"/api/approvals/{pending[0]['id']}/decide",
        json={"decision": "approve", "note": "Verified by SRE"},
    ).json()
    assert decision["status"] == "applied"
    assert decision["drift_after"]["drift_score"] < drift_before
    assert decision["drift_after"]["max_retry_amplification"] <= 4.0

    sink_path: Path = isolated_env["sink_path"]
    assert sink_path.exists()
    assert "remediation.patch_applied" in sink_path.read_text(encoding="utf-8")

    audit_verify = api_client.get("/api/audit-logs/verify").json()
    assert audit_verify["valid"] is True


def test_mandatory_scenario_2_complex_coordination_and_adversarial_defense(api_client):
    ws = api_client.get("/api/workspaces/ws-kestrel-shadow-bypass").json()
    assert len(ws["threats"]) >= 3  # Prompt injection caught on ingestion

    inv = api_client.post(
        "/api/workspaces/ws-kestrel-shadow-bypass/investigate",
        json={"llm_mode": "deterministic"},
    ).json()
    assert inv["status"] == "completed"
    assert inv["root_cause_service"] == "fx-pricing-engine"
    assert inv["summary"]["security_verdict"]["quarantined_prompt_injections"] >= 3
    assessments = inv["summary"]["assessments"]
    assert any(a["verdict"] == "confirmed" and a["service"] == "fx-pricing-engine" for a in assessments)
    assert any(a["verdict"] == "refuted" for a in assessments)


def test_mandatory_scenario_3_failure_and_checkpoint_recovery(api_client):
    inv_crashed = api_client.post(
        "/api/workspaces/ws-kestrel-recovery-drill/investigate",
        json={
            "llm_mode": "deterministic",
            "inject_crash_after_step": "causal_diagnosis",
            "inject_llm_failure": True,
        },
    ).json()
    assert inv_crashed["status"] == "paused_on_error"
    assert len(inv_crashed["checkpoints"]) == 3

    inv_resumed = api_client.post(
        f"/api/investigations/{inv_crashed['id']}/resume",
        json={"llm_mode": "deterministic"},
    ).json()
    assert inv_resumed["status"] == "completed"
    assert len(inv_resumed["checkpoints"]) == 6
    assert inv_resumed["root_cause_service"] == "clearing-worker"
    assert len(inv_resumed["summary"]["reused_checkpoints"]) == 3
