# FAULTLINE — Architectural Decision Records (ADRs)

## ADR-001: Separate Deterministic Graph/MILP Math from Probabilistic LLM Synthesis
- **Context:** Pure LLM agents hallucinate causal paths, miscalculate multiplicative retry storms, and struggle with exact combinatorial optimization.
- **Decision:** Compute all structural diffs (`NetworkX`), temporal causal attribution, discrete-event simulation (`NumPy/SciPy`), and remediation selection (`PuLP` CBC) deterministically. Route narrative synthesis, multimodal diagram interpretation, and executive postmortem drafting through `llm/router.py`.
- **Consequences:** 100% reproducible mathematical baselines, zero dependence on live LLM availability for core safety checks, and verifiable counterfactual scores.

## ADR-002: SQLite WAL + Step-Level Checkpoints over Heavy Distributed Brokers
- **Context:** Docker daemon is unavailable in the local Windows environment, and a modular single-process FastAPI backend with SQLite WAL provides ACID transactions without operational fragility.
- **Decision:** Use SQLAlchemy 2.0 + SQLite with `journal_mode=WAL` and `foreign_keys=ON`, persisting each agent step to `agent_checkpoints`.
- **Consequences:** Zero external daemon dependencies for local execution while preserving genuine crash-and-resume durability across process interruptions.

## ADR-003: Dual-Engine LLM Router with Circuit Breaker (`auto | gemini | deterministic`)
- **Context:** External API calls can hit quota limits, transient timeouts, or offline CI environments.
- **Decision:** Implement `google-genai` (`gemini-2.5-flash`) wrapped in a state-machine circuit breaker (closed -> open -> half-open) that degrades cleanly to deterministic neuro-symbolic synthesis and records exact provider/circuit telemetry.
- **Consequences:** Tests and benchmarks execute deterministically with zero API cost, while live environments gain Gemini multimodal & reasoning enhancement with built-in resilience.

## ADR-004: Swiss-Seismograph Visual Identity
- **Context:** Generic dark-purple/cyan gradients obscure high-density engineering telemetry.
- **Decision:** Adopt an editorial cartographic palette (Paper Bone `#F4F0E8`, Iron Ink `#171614`, Seismic Vermilion `#C93B24`, Drafting Cobalt `#1E4E79`) with `Bricolage Grotesque`, `IBM Plex Sans`, and `IBM Plex Mono`, plus a light/dark theme toggle.
- **Consequences:** Crisp data legibility, WCAG-compliant contrast, and zero decorative visual noise.
