# FAULTLINE — System Architecture

## 1. Architectural Overview

FAULTLINE separates **deterministic mathematical computation** (graph diffing, lag-aware causal inference, discrete-event simulation, MILP optimization, cryptographic auditing) from **probabilistic AI synthesis** (multimodal vision parsing, hypothesis narration, postmortem drafting). Every AI output is bounded by schema contracts, sanitized inputs, and counterfactual verification.

```mermaid
flowchart LR
    subgraph Ingestion["Multimodal Ingestion & Sanitization"]
        D["Architecture Diagram<br/>(PNG / SVG)"] --> DP["Diagram Parser<br/>(OpenCV / SVG / Gemini Vision)"]
        Y["IaC Manifests<br/>(YAML)"] --> IP["IaC Parser"]
        T["Runtime Telemetry<br/>(JSONL Spans & Logs)"] --> SAN["Prompt-Injection<br/>Sanitizer"] --> TP["Telemetry Parser"]
        P["SLO & Trust Policies"] --> PP["Policy Parser"]
    end

    subgraph Core["Deterministic Analytical Engines"]
        DP & IP & TP & PP --> DRIFT["3-Layer Drift Engine<br/>(6 Drift Classes)"]
        TP & DRIFT --> CAUSAL["Lag-Aware Causal RCA<br/>(Onset & Backward Attribution)"]
        DRIFT & CAUSAL --> TWIN["Discrete-Event Chaos Twin<br/>(Counterfactual Simulator)"]
        DRIFT & TWIN --> MILP["PuLP MILP Optimizer<br/>(Cost vs SLO Constraints)"]
    end

    subgraph Agents["Durable 6-Agent Council + PROV-AGENT"]
        SUP["Supervisor"] --> TOP["Topology Analyst"]
        SUP --> DIAG["Causal Diagnoser"]
        TOP & DIAG --> FALS["Adversarial Falsifier<br/>(Runs Chaos Twin)"]
        FALS --> SEC["Security & Policy Auditor"]
        SEC --> REM["Remediation Architect<br/>(Runs PuLP + Diff)"]
        REM --> PROV["W3C PROV-AGENT Lineage"]
        Agents <--> CP[("SQLite WAL<br/>Checkpoints")]
    end

    subgraph Governance["Governance, Automation & Interfaces"]
        REM --> HITL["Human Approval Queue"]
        HITL --> PATCH["YAML Patcher & Rollback"]
        HITL --> AUDIT["SHA-256 Hash-Chained Audit Log"]
        API["FastAPI + WebSocket Hub"] <--> UI["React Swiss-Seismograph UI"]
        MCP["MCP JSON-RPC 2.0 Server<br/>(stdio & /mcp/rpc)"] <--> Core & Agents
    end
```

## 2. Multi-Agent Orchestration & Data Flow

```mermaid
sequenceDiagram
    participant U as Operator / Webhook
    participant SUP as Supervisor
    participant TOP as Topology Analyst
    participant DIAG as Causal Diagnoser
    participant FALS as Adversarial Falsifier
    participant TWIN as Chaos Twin Engine
    participant SEC as Security Auditor
    participant REM as Remediation Architect
    participant HITL as Approval Queue

    U->>SUP: Start Investigation (Workspace ID)
    SUP->>TOP: Analyze Blueprint vs IaC vs Runtime Drift
    SUP->>DIAG: Run Lag-Aware Causal Attribution
    TOP-->>FALS: 6-Class Drift Findings + Centrality
    DIAG-->>FALS: Top-K Root Cause Hypotheses
    FALS->>TWIN: Simulate Counterfactual Rollouts per Hypothesis
    TWIN-->>FALS: Temporal Fit & Onset-Order Agreement Scores
    FALS-->>SEC: Confirmed Root Cause + Refuted Hypotheses
    SEC-->>REM: Policy Constraints + Quarantined Injection Threats
    REM->>HITL: MILP-Optimal Unified YAML Patch + Patched Twin Proof
```

## 3. Component Boundaries & Data Ownership

| Module | Responsibility | Persisted Tables |
| :--- | :--- | :--- |
| `faultline/security/` | Prompt-injection sanitization, RBAC scopes, HMAC verification, SHA-256 audit chain | `audit_logs` |
| `faultline/ingestion/` | Parsing PNG/SVG diagrams, YAML IaC, JSONL telemetry, policy specs | `artifacts`, `topology_snapshots` |
| `faultline/engine/` | Drift classification, lag-aware causal DAG, Chaos Twin, PuLP MILP solver | `drift_reports` |
| `faultline/llm/` | Dual-engine `google-genai` + circuit-breaker fallback router | — |
| `faultline/agents/` | 6-agent council, SQLite step checkpointing, W3C PROV-AGENT export | `investigations`, `agent_checkpoints`, `agent_messages`, `prov_records` |
| `faultline/automation/` | Unified YAML diffing/application, HITL approvals, idempotent webhooks | `approval_requests`, `webhook_events` |
| `faultline/mcp_server/` | MCP JSON-RPC 2.0 `tools/*` & `resources/*` over stdio & HTTP | — |

## 4. Database Schema Overview

SQLite in WAL mode (`PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;`) managed via SQLAlchemy 2.0 ORM and Alembic migrations:
- `workspaces`: Scenario/project metadata, active policy/IaC text, LLM mode preference.
- `artifacts`: Raw ingested files (diagram PNG/SVG path, IaC YAML, telemetry JSONL, policy YAML) + SHA-256 digest + sanitization threat summary.
- `topology_snapshots`: Canonical Blueprint, IaC, and Runtime graph JSON snapshots.
- `drift_reports`: Computed drift findings, retry amplification factors, articulation points.
- `investigations`: Investigation lifecycle (`pending|running|paused_on_error|completed|failed`), current step, selected root cause, LLM telemetry, markdown postmortem.
- `agent_checkpoints`: Step-keyed JSON checkpoints enabling crash/resume recovery without re-running completed agents.
- `agent_messages`: Typed inter-agent message log with evidence references.
- `prov_records`: W3C PROV-AGENT entities, activities, agents, and derivation edges.
- `approval_requests`: Proposed remediation patches, MILP proof metrics, unified diff, status (`pending|approved|rejected|applied`).
- `audit_logs`: Append-only records linked by `prev_hash` and `entry_hash` (SHA-256).
- `webhook_events`: Inbound webhook idempotency keys and outbound sink delivery records.
