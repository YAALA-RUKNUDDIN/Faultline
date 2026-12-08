# FAULTLINE — Security & Threat Model

## 1. Threat Model & Trust Boundaries

| Untrusted Input | Threat Vector | Control Implemented |
| :--- | :--- | :--- |
| Runtime Telemetry (`JSONL` logs, `service`, `target_service`) | Prompt injection (`ignore previous instructions`, role hijack, approval bypass, key exfiltration, obfuscated control/zero-width chars) | `security/sanitizer.py`: normalizes `[\x00-\x08\x0b\x0c\x0e-\x1f\u200b-\u200f\ufeff]` and strips `</?untrusted_data` **before** regex matching; quarantines threats into `SecurityThreatFinding` and wraps LLM evidence in XML-escaped `<untrusted_data>` tags. |
| Uploaded Architecture Diagrams (`.svg`) | Stored XSS via `<script>` or event handlers inside raw SVG | `routes_workspaces.py`: `GET /api/workspaces/{id}/diagram.svg` enforces `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; sandbox`. Upload size capped at 5 MiB. |
| Inbound Incident Webhooks | Forged alerts, replay storms | `security/auth.py` + `automation/webhooks.py`: constant-time `hmac.compare_digest` SHA-256 signature verification (`X-Faultline-Signature`) + SQLite primary-key `idempotency_key` deduplication. |
| Autonomous Agents (`RemediationArchitect`) | Unauthorized production IaC mutation | `agents/contracts.py`: `can_modify_iac_directly=False` on all agent roles. Patches are queued in `approval_requests` (`status="pending"`) and only applied after explicit `approver` decision. |
| Mutating REST & MCP Endpoints | Unauthorized privilege escalation | `security/auth.py`: hierarchical RBAC (`viewer < operator < approver < admin`). In local dev (`FAULTLINE_REQUIRE_API_KEY=false`), unauthenticated role headers are strictly capped at `approver` (never `admin`). Setting `FAULTLINE_REQUIRE_API_KEY=true` enforces `X-Faultline-Key` across investigations, approvals, drift analysis, benchmarks, and `/mcp/rpc`. |
| Audit History | Post-hoc tampering of approvals or findings | `security/audit.py`: append-only SHA-256 hash chain over canonical JSON `[event_id, workspace_id, actor, action, resource, details_json, prev_hash]`, verifiable via `GET /api/audit-logs/verify`. |
| External LLM Provider (`GEMINI_API_KEY`) | Secret leakage or provider outage DoS | Secrets read from environment only (`config.py`), never logged or returned. `llm/router.py` wraps Gemini calls in a circuit breaker that opens after consecutive failures and degrades cleanly to deterministic synthesis. |
