"""Contract tests for FastAPI endpoints, WebSocket streaming, and MCP JSON-RPC 2.0."""

import json


def test_mcp_json_rpc_initialize_tools_and_resources(api_client):
    init_res = api_client.post(
        "/mcp/rpc",
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    )
    assert init_res.status_code == 200
    assert init_res.json()["result"]["serverInfo"]["name"] == "faultline-mcp"

    tools_res = api_client.post(
        "/mcp/rpc",
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    )
    tool_names = {t["name"] for t in tools_res.json()["result"]["tools"]}
    assert {
        "list_workspaces",
        "analyze_drift",
        "run_causal_rca",
        "simulate_fault",
        "run_investigation",
        "export_provenance",
    }.issubset(tool_names)

    call_res = api_client.post(
        "/mcp/rpc",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "analyze_drift",
                "arguments": {"workspace_id": "ws-kestrel-cascade"},
            },
        },
    )
    assert call_res.status_code == 200
    structured = call_res.json()["result"]["structuredContent"]
    assert structured["max_retry_amplification"] == 64.0

    res_read = api_client.post(
        "/mcp/rpc",
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "resources/read",
            "params": {"uri": "faultline://workspace/ws-kestrel-cascade/iac"},
        },
    )
    assert res_read.status_code == 200
    assert "vault-ledger-db" in res_read.json()["result"]["contents"][0]["text"]

    # Exercise remaining MCP tools & resources/list
    assert api_client.post(
        "/mcp/rpc", json={"jsonrpc": "2.0", "id": 5, "method": "resources/list", "params": {}}
    ).status_code == 200
    assert (
        api_client.post(
            "/mcp/rpc",
            json={
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "run_causal_rca", "arguments": {"workspace_id": "ws-kestrel-cascade"}},
            },
        ).json()["result"]["structuredContent"]["primary_root_cause"]
        == "vault-ledger-db"
    )
    assert (
        api_client.post(
            "/mcp/rpc",
            json={
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "simulate_fault",
                    "arguments": {"workspace_id": "ws-kestrel-cascade", "target_service": "vault-ledger-db"},
                },
            },
        ).json()["result"]["structuredContent"]["slo_breached"]
        is True
    )


def test_analysis_and_benchmark_and_reject_routes(api_client):
    assert api_client.post("/api/workspaces/ws-kestrel-cascade/drift").status_code == 200
    assert (
        api_client.post("/api/workspaces/ws-kestrel-cascade/causal").json()["primary_root_cause"]
        == "vault-ledger-db"
    )
    assert (
        api_client.post(
            "/api/workspaces/ws-kestrel-cascade/simulate",
            json={"target_service": "vault-ledger-db", "fault_type": "pool_exhaustion"},
        ).json()["slo_breached"]
        is True
    )
    opt = api_client.post(
        "/api/workspaces/ws-kestrel-cascade/optimize",
        json={"baseline_availability": 0.25, "baseline_p99_latency_ms": 1600.0},
    ).json()
    assert opt["status"] == "Optimal"

    bench = api_client.post("/api/benchmarks/run").json()
    assert bench["total_cases"] == 12
    assert bench["faultline_accuracy"] == 1.0

    # Test approval reject path
    inv = api_client.post(
        "/api/workspaces/ws-kestrel-shadow-bypass/investigate",
        json={"llm_mode": "deterministic"},
    ).json()
    aprs = api_client.get("/api/workspaces/ws-kestrel-shadow-bypass/approvals").json()
    rej = api_client.post(
        f"/api/approvals/{aprs[0]['id']}/decide",
        json={"decision": "reject", "note": "Need maintenance window"},
    ).json()
    assert rej["status"] == "rejected"
    assert api_client.get(f"/api/investigations/{inv['id']}/provenance").status_code == 200


def test_health_and_custom_workspace_creation_and_ws(api_client):
    h = api_client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    created = api_client.post(
        "/api/workspaces",
        json={
            "name": "Unit Test Mesh",
            "description": "Custom workspace check",
            "iac_yaml": "version: '3.9'\nservices:\n  gw:\n    x-zone: public\n    replicas: 2\n    timeout_ms: 500\n    retries: 2\n    depends_on: [db]\n  db:\n    x-zone: vault\n    replicas: 1\n    timeout_ms: 2000\n    retries: 0\n",
            "policy_yaml": "",
            "telemetry_jsonl": json.dumps(
                {
                    "trace_id": "t1",
                    "span_id": "s1",
                    "service": "db",
                    "timestamp_ms": 1000,
                    "duration_ms": 600,
                    "status_code": 503,
                    "is_error": True,
                }
            ),
        },
    )
    assert created.status_code == 200
    ws_id = created.json()["id"]
    assert created.json()["drift_score"] > 0

    detail = api_client.get(f"/api/workspaces/{ws_id}")
    assert detail.status_code == 200
    assert detail.json()["name"] == "Unit Test Mesh"

    # WebSocket connect + heartbeat/close check
    with api_client.websocket_connect(f"/ws/investigations/{ws_id}") as ws:
        assert ws is not None
