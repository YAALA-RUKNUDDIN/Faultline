# FAULTLINE — API & MCP Specification

## 1. REST & WebSocket Endpoints

Interactive OpenAPI documentation is available at `/docs` when running the FastAPI server.

### Health
- `GET /health` -> `{status, version, llm_mode, gemini_key_configured, circuit_breaker_state}`

### Workspaces & Multimodal Artifacts (`/api/workspaces`)
- `GET /api/workspaces` -> list all workspaces with latest `drift_score`.
- `GET /api/workspaces/{workspace_id}` -> full workspace detail: `iac_yaml`, `policy_yaml`, `topology` (`blueprint`, `iac`, `runtime`, `policy`), `drift_report`, `threats`, `telemetry_sample`, `artifacts`.
- `GET /api/workspaces/{workspace_id}/diagram.png` -> PNG diagram asset.
- `GET /api/workspaces/{workspace_id}/diagram.svg` -> CSP-sandboxed SVG diagram asset.
- `POST /api/workspaces` -> create custom workspace from `iac_yaml`, `policy_yaml`, `telemetry_jsonl`, optional `diagram_svg` (requires `operator`).
- `POST /api/workspaces/{workspace_id}/upload-diagram` -> upload `.png` or `.svg` (<= 5 MiB, requires `operator`).

### Analytical & Simulation Engines (`/api/workspaces/{workspace_id}`)
- `POST /drift` -> recompute and persist 3-layer `DriftReport` (`operator`).
- `POST /causal` -> compute lag-aware `CausalReport` (`viewer`).
- `POST /simulate` -> run `FaultInjectionRequest` on Chaos Twin (`viewer`).
- `POST /optimize` -> run PuLP MILP remediation optimizer (`viewer`).

### Multi-Agent Forensics & Provenance
- `POST /api/workspaces/{workspace_id}/investigate` -> body `{llm_mode, inject_crash_after_step, inject_llm_failure}` (`operator`).
- `POST /api/investigations/{investigation_id}/resume` -> resume paused investigation from SQLite checkpoints; returns `409 Conflict` if already completed (`operator`).
- `GET /api/workspaces/{workspace_id}/investigations` -> list investigations for workspace.
- `GET /api/investigations/{investigation_id}` -> full investigation state, checkpoints, messages, summary, postmortem, and PROV-JSON.
- `GET /api/investigations/{investigation_id}/provenance` -> W3C PROV-AGENT JSON bundle.
- `WS /ws/investigations/{investigation_id}` -> real-time agent lifecycle events (`started`, `completed`, `paused`, `resumed`, `heartbeat`).

### Governance, Approvals, Audit & Webhooks
- `GET /api/workspaces/{workspace_id}/approvals` -> list remediation approval requests.
- `POST /api/approvals/{approval_id}/decide` -> `{decision: "approve"|"reject", note}` (`approver`). Approving applies the YAML patch, recomputes drift, emits outbound sink event, and logs to SHA-256 audit chain.
- `GET /api/audit-logs?limit=50` -> inspect hash-chained audit events (`1 <= limit <= 500`).
- `GET /api/audit-logs/verify` -> verify entire SHA-256 chain integrity.
- `POST /api/webhooks/incident` -> HMAC-SHA256 verified (`X-Faultline-Signature`) + idempotent (`X-Idempotency-Key`) incident trigger.
- `GET /api/webhooks/outbound-sink?limit=20` -> inspect local outbound webhook deliveries (`1 <= limit <= 200`).

### Benchmarks
- `POST /api/benchmarks/run` -> execute 12-case comparative benchmark (`operator`).
- `GET /api/benchmarks/latest` -> fetch latest saved benchmark report.

---

## 2. Model Context Protocol (MCP) JSON-RPC 2.0

Available via both `POST /mcp/rpc` (HTTP, requires `operator`) and `python -m faultline.mcp_server.server` (stdio):

- **Methods:** `initialize`, `tools/list`, `tools/call`, `resources/list`, `resources/read`
- **Tools:**
  1. `list_workspaces`
  2. `analyze_drift(workspace_id)`
  3. `run_causal_rca(workspace_id)`
  4. `simulate_fault(workspace_id, target_service, fault_type, severity)`
  5. `run_investigation(workspace_id, llm_mode)`
  6. `export_provenance(investigation_id)`
- **Resources:** `faultline://workspace/{workspace_id}/iac`
