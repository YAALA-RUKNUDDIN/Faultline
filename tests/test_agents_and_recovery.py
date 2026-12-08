"""Tests for 6-agent council, counterfactual falsification, checkpoint crash/resume, and LLM circuit breaker."""

from faultline.agents.orchestrator import execute_investigation
from faultline.llm.router import CircuitBreaker, LLMRouter
from faultline.models.db import AgentCheckpointRow
from faultline.seeds.bootstrap import ensure_seed_workspaces
from sqlalchemy import select


def test_crash_and_checkpoint_resume_reuses_completed_steps(isolated_env):
    SessionTesting = isolated_env["SessionTesting"]
    with SessionTesting() as db:
        ensure_seed_workspaces(db)

        inv_paused = execute_investigation(
            db,
            workspace_id="ws-kestrel-recovery-drill",
            actor="tester",
            llm_mode="deterministic",
            inject_crash_after_step="causal_diagnosis",
            inject_llm_failure=True,
        )
        assert inv_paused.status == "paused_on_error"
        cps_before = list(
            db.execute(
                select(AgentCheckpointRow).where(
                    AgentCheckpointRow.investigation_id == inv_paused.id
                )
            ).scalars()
        )
        assert [c.step_name for c in cps_before] == [
            "supervisor_plan",
            "topology_analysis",
            "causal_diagnosis",
        ]

        # Resume from checkpoint
        inv_resumed = execute_investigation(
            db,
            workspace_id="ws-kestrel-recovery-drill",
            actor="tester",
            llm_mode="deterministic",
            existing_investigation_id=inv_paused.id,
        )
        assert inv_resumed.status == "completed"
        assert inv_resumed.root_cause_service == "clearing-worker"
        cps_after = list(
            db.execute(
                select(AgentCheckpointRow).where(
                    AgentCheckpointRow.investigation_id == inv_paused.id
                )
            ).scalars()
        )
        assert len(cps_after) == 6
        import json

        summary = json.loads(inv_resumed.summary_json)
        assert sorted(summary["reused_checkpoints"]) == [
            "causal_diagnosis",
            "supervisor_plan",
            "topology_analysis",
        ]


def test_completed_investigation_cannot_be_resumed_and_healthy_telemetry_works(api_client):
    inv = api_client.post(
        "/api/workspaces/ws-kestrel-cascade/investigate",
        json={"llm_mode": "deterministic"},
    ).json()
    assert inv["status"] == "completed"
    # Attempting to resume an already completed investigation returns 409 Conflict
    res = api_client.post(
        f"/api/investigations/{inv['id']}/resume",
        json={"llm_mode": "deterministic"},
    )
    assert res.status_code == 409

    # Zero-error healthy telemetry investigation succeeds without crashing
    import json

    ws = api_client.post(
        "/api/workspaces",
        json={
            "name": "Healthy Mesh",
            "description": "No errors",
            "iac_yaml": "version: '3.9'\nservices:\n  api:\n    x-zone: public\n    replicas: 2\n    timeout_ms: 1500\n    retries: 1\n    circuit_breaker: true\n",
            "policy_yaml": "",
            "telemetry_jsonl": json.dumps(
                {
                    "trace_id": "ok-1",
                    "span_id": "ok-sp-1",
                    "service": "api",
                    "timestamp_ms": 1000,
                    "duration_ms": 18.0,
                    "status_code": 200,
                    "is_error": False,
                }
            ),
        },
    ).json()
    healthy_inv = api_client.post(
        f"/api/workspaces/{ws['id']}/investigate",
        json={"llm_mode": "deterministic"},
    )
    assert healthy_inv.status_code == 200
    assert healthy_inv.json()["status"] == "completed"
    assert healthy_inv.json()["root_cause_service"] is None


def test_llm_circuit_breaker_opens_and_falls_back_cleanly():
    router = LLMRouter(mode="auto", breaker=CircuitBreaker(threshold=2, cooldown_seconds=60.0))
    txt1, tel1 = router.synthesize_text(
        system_instruction="sys",
        prompt="hello",
        deterministic_fallback="fallback-1",
        force_failure=True,
    )
    assert txt1 == "fallback-1"
    assert tel1.fallback_used is True
    assert tel1.circuit_state == "closed"

    txt2, tel2 = router.synthesize_text(
        system_instruction="sys",
        prompt="hello",
        deterministic_fallback="fallback-2",
        force_failure=True,
    )
    assert txt2 == "fallback-2"
    assert tel2.circuit_state == "open"

    # Subsequent call with open circuit immediately uses fallback without failure injection
    txt3, tel3 = router.synthesize_text(
        system_instruction="sys",
        prompt="hello",
        deterministic_fallback="fallback-3",
        force_failure=False,
    )
    assert txt3 == "fallback-3"
    assert tel3.fallback_used is True
    assert "circuit_breaker_open" in tel3.reason
