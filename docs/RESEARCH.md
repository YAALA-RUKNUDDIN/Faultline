# FAULTLINE — Research & Opportunity Discovery

## 1. Problem Synthesis & Market Gap

Production outages in distributed systems rarely stem from a single isolated bug. Instead, they emerge from the widening divergence across three disconnected layers of truth:

1. **Intended Architecture (Design Blueprints):** Architecture diagrams (PNG/SVG whiteboards, C4 models) defining service boundaries, trust zones, and nominal dependencies.
2. **Declared Infrastructure (IaC):** `docker-compose.yml`, Kubernetes manifests, and service-mesh policies encoding timeouts, retry counts, replica topology, and connection pools.
3. **Observed Runtime (Telemetry):** Distributed OpenTelemetry trace spans, structured logs, and latency/error time series reflecting what actually runs in production.

Traditional AIOps platforms and incident chatbots inspect telemetry in isolation, missing structural drift (shadow dependencies, timeout inversions, retry amplification) and falling prey to **spatio-temporal lag**: downstream edge gateways report errors minutes after an upstream database pool saturates, causing naive error-count heuristics to blame the symptom rather than the root cause.

---

## 2. Verified Academic & Open-Source Foundations (2025–2026)

| Reference | Venue / Identifier | Core Technical Contribution | How FAULTLINE Builds On It |
| :--- | :--- | :--- | :--- |
| **PROV-AGENT** | IEEE e-Science 2025 (`arXiv:2508.02866`) | Extends W3C PROV with MCP observability to track prompts, tool calls, and state transitions across agentic workflows. | FAULTLINE implements a concrete W3C PROV-AGENT lineage graph (`entities`, `activities`, `agents`, `wasGeneratedBy`, `used`, `wasAttributedTo`) persisted in SQLite and exportable as PROV-JSON. |
| **AgentTrace** | ICLR 2026 Workshop (`arXiv:2603.14688`) & AAAI 2026 (`arXiv:2602.10133`) | Structured logging and causal graph reconstruction from agent/service logs, tracing backward from error states without heavy runtime LLM overhead. | FAULTLINE implements deterministic lag-aware spatio-temporal causal DAG construction and backward root-cause attribution (`engine/causal.py`) separate from probabilistic LLM narration. |
| **LATS-RCA** | arXiv 2026 | Reframes microservice RCA as tree-structured hypothesis search guided by intermediate reflection scores rather than linear greedy ReAct loops. | FAULTLINE pairs multi-hypothesis scoring with an explicit **Adversarial Falsifier Agent** that tests candidate root causes against a counterfactual simulator. |
| **Graph-Augmented Multi-Agent Robust RCA** | Zou et al., Tech Science Press 2026 | Combines multimodal anomaly fusion graphs with SRE-aligned Navigator, Diagnoser, and adversarial Verifier roles. | FAULTLINE generalizes this from metrics/logs/traces to **Diagram + IaC + Telemetry + Policy**, adding a discrete-event Chaos Twin and PuLP MILP optimizer. |
| **Model Context Protocol (MCP)** | `modelcontextprotocol/python-sdk` | Standardized JSON-RPC 2.0 protocol for decoupling agent clients from tools and resources via stdio and HTTP. | FAULTLINE ships a compliant MCP JSON-RPC 2.0 server (`mcp_server/server.py`) over both stdio and `/mcp/rpc` HTTP transport. |

---

## 3. Candidate Concept Evaluation Matrix

Four distinct architectural directions were evaluated on a 100-point weighted rubric before selection:

| Criterion (Weight) | C1: Multimodal Drift & Chaos Forensics (**FAULTLINE**) | C2: Epistemic Claim Auditor | C3: Multi-Agent FinOps Optimizer | C4: Autonomous Test Synthesizer |
| :--- | :---: | :---: | :---: | :---: |
| Technical Sophistication (15) | **14** | 12 | 11 | 11 |
| Originality & Category Creation (15) | **14** | 12 | 9 | 10 |
| Interconnectivity & System Intelligence (15) | **15** | 12 | 12 | 11 |
| Multimodal Potential (15) | **14** | 10 | 7 | 8 |
| Deterministic + AI Engineering Rigor (15) | **14** | 11 | 13 | 12 |
| Practical Usefulness & Demo Clarity (15) | **14** | 11 | 12 | 11 |
| Feasibility & Reliability (10) | **9** | 9 | 9 | 8 |
| **Total (100)** | **94** | 77 | 73 | 71 |

**Selection:** **FAULTLINE** scored highest (94/100) because it genuinely unifies four modalities (visual architecture diagrams, YAML IaC, JSONL distributed traces, and policy specs) with deterministic graph algorithms, discrete-event simulation, mathematical optimization (MILP), adversarial multi-agent reasoning, durable checkpoint recovery, and human-gated remediation.

---

## 4. Original Contributions vs. Reused Foundations

- **Reused Open-Source Foundations:** FastAPI, SQLAlchemy 2.0, Pydantic v2, NetworkX, NumPy/SciPy, PuLP (CBC MILP solver), OpenCV/Pillow, React 19 + Vite 6, `google-genai` SDK.
- **Original Contributions in FAULTLINE:**
  1. **Three-Layer Cross-Modal Graph Diff Engine (`engine/drift.py`):** Maps visual diagram extractions, IaC manifests, and runtime trace edges into a unified canonical topology to classify 6 structural & resilience drift classes (`shadow_dependency`, `phantom_component`, `trust_boundary_violation`, `retry_amplification`, `timeout_inversion`, `single_point_of_failure`).
  2. **Counterfactual Falsification Loop (`agents/roles.py` + `engine/simulator.py`):** Instead of trusting LLM explanations, the Adversarial Falsifier executes discrete-event Chaos Twin rollouts for each candidate root cause and computes a temporal alignment fit score against observed spans, refuting hypotheses that violate onset precedence or cascade dynamics.
  3. **Optimal Policy-Constrained Patching (`engine/optimizer.py` + `automation/patches.py`):** Formulates remediation selection as a Mixed-Integer Linear Program (MILP) minimizing operational cost subject to SLO, retry-amplification, and trust-boundary constraints, producing real unified YAML diffs gated by human approval and SHA-256 hash-chained audit records.
  4. **Resilient Checkpoint DAG & Dual-Engine LLM Router (`agents/orchestrator.py` + `llm/router.py`):** Step-level SQLite checkpointing allows interrupted multi-agent investigations to resume without recomputing completed stages, while an automatic circuit breaker shifts seamlessly to deterministic neuro-symbolic synthesis when external LLM providers fail.
