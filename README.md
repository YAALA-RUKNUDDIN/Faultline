# FAULTLINE

**Multimodal Architecture-to-Runtime Drift, Counterfactual Chaos Twin & Multi-Agent Causal Forensics Ecosystem**

FAULTLINE unifies four disconnected engineering artifacts—architecture diagrams (**PNG/SVG**), declared Infrastructure-as-Code (**YAML**), distributed runtime telemetry (**OpenTelemetry-style JSONL spans/logs**), and **SLO & trust-boundary policies**—into a deterministic-plus-agentic reliability workbench.

---

## Key Capabilities

1. **Multimodal Ingestion & Quarantine (`backend/faultline/ingestion/`, `security/sanitizer.py`)**
   - Parses SVG architecture XML, detects rectangular service bounding boxes in PNG diagrams via **OpenCV**, and optionally fuses **Gemini 2.5 Flash** vision extraction.
   - Parses Docker Compose / service-mesh YAML and deduplicates JSONL runtime spans while normalizing control/zero-width obfuscation characters and quarantining embedded prompt-injection payloads before any agent reads them.
2. **Three-Layer Cross-Modal Drift Engine (`backend/faultline/engine/drift.py`)**
   - Diffs **Blueprint vs. IaC vs. Runtime** topologies to surface all 6 structural & resilience drift classes: `phantom_component`, `shadow_dependency`, `trust_boundary_violation`, `timeout_inversion`, `retry_amplification`, and `single_point_of_failure`.
3. **Lag-Aware Spatio-Temporal Causal RCA (`backend/faultline/engine/causal.py`)**
   - Reconstructs causal precedence across dependency edges so upstream root causes (`vault-ledger-db`, `fx-pricing-engine`, `clearing-worker`) are separated from downstream retry-storm symptom hubs (`edge-gateway`).
4. **Counterfactual Chaos Twin & PuLP MILP Optimizer (`engine/simulator.py`, `engine/optimizer.py`)**
   - Executes 30-tick discrete-event cascade rollouts to compute temporal counterfactual fit scores and disprove false hypotheses.
   - Solves a Mixed-Integer Linear Program (**PuLP CBC**) to select the minimum-cost remediation set satisfying availability, latency, retry-amplification, and mandatory trust-boundary constraints, producing unified YAML diffs.
5. **Durable 6-Agent Council & W3C PROV-AGENT Lineage (`backend/faultline/agents/`)**
   - Coordinates `Supervisor`, `TopologyAnalyst`, `CausalDiagnoser`, `AdversarialFalsifier`, `SecurityAuditor`, and `RemediationArchitect` with per-step **SQLite WAL checkpoints**, crash/resume recovery, WebSocket streaming, and **W3C PROV-JSON** export.
6. **Human-Gated Governance, Audit Chain & MCP Server (`automation/`, `mcp_server/`)**
   - Enforces RBAC + HITL approvals before mutating IaC YAML, verifies inbound HMAC-SHA256 webhooks with idempotency, appends **SHA-256 hash-chained audit logs**, and exposes 6 tools + workspace resources over **Model Context Protocol (MCP) JSON-RPC 2.0** (`stdio` and `POST /mcp/rpc`).

---

## Visual Workbench Screenshots

| View | Preview |
| :--- | :--- |
| **Topology & Drift Map + OpenCV/SVG Overlay** | [01-topology-light.png](docs/screenshots/01-topology-light.png) |
| **6-Agent Council & Adversarial Falsification** | [02-agents-scenario1.png](docs/screenshots/02-agents-scenario1.png) |
| **Counterfactual Chaos Twin Seismograph** | [03-chaos-twin.png](docs/screenshots/03-chaos-twin.png) |
| **HITL Patch Applied & SHA-256 Audit Chain** | [04-governance-applied.png](docs/screenshots/04-governance-applied.png) |
| **Scenario 3 Checkpoint Resume & Live WS** | [05-scenario3-resumed.png](docs/screenshots/05-scenario3-resumed.png) |
| **12-Case Benchmark & MCP Lab (Dark Mode)** | [06-benchmarks-dark.png](docs/screenshots/06-benchmarks-dark.png) |

---

## Quickstart (Local Execution)

### Prerequisites
- Python 3.11+ (tested on Python 3.14.7)
- Node.js 20+ (tested on Node v22.23.1, npm 10.9.8)

### 1. Backend Setup & Run
```powershell
python -m pip install -e . --no-build-isolation --no-deps
python -m alembic upgrade head
python -m uvicorn faultline.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend Workbench Run
```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```
Open `http://127.0.0.1:5173` in your browser.

### 3. Run Tests & Benchmark
```powershell
python -m pytest --cov=faultline
python benchmarks/run_benchmark.py
```

### 4. MCP JSON-RPC 2.0 Server (stdio)
```powershell
python -m faultline.mcp_server.server
```
Send newline-delimited JSON-RPC requests such as `{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}`.

---

## Documentation Index

- [Project Vision](docs/PROJECT_VISION.md)
- [Research & Foundations](docs/RESEARCH.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Architectural Decisions (ADRs)](docs/DECISIONS.md)
- [Security & Threat Model](docs/SECURITY.md)
- [API & MCP Specification](docs/API_SPECIFICATION.md)
- [Test & Benchmark Report](docs/TEST_REPORT.md)
- [Demo Guide](docs/DEMO_GUIDE.md)
- [Known Limitations](docs/KNOWN_LIMITATIONS.md)
- [Developer Handover & Scorecard](docs/HANDOVER.md)
