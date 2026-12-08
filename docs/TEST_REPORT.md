# FAULTLINE — Test, Benchmark & Verification Report

All numbers below were directly observed after final code and UI fixes.

---

## 1. Automated Backend Test Suite (`pytest --cov=faultline`)

- **Command:** `python -m pytest --cov=faultline --cov-report=term-missing`
- **Result:** **21 passed, 0 failed** in `14.94s`
- **Overall Backend Statement Coverage:** **89%** (`2311` statements, `257` missed)
- **Key Module Coverage:**
  - `schemas.py`, `contracts.py`, `provenance.py`, `config.py`, `policy_parser.py`, `sanitizer.py`, `webhooks.py`: **100%**
  - `causal.py`: **99%**, `drift.py`: **98%**, `audit.py`: **97%**, `roles.py`: **97%**, `routes_analysis.py`: **97%**, `patches.py`: **96%**, `telemetry_parser.py`: **95%**
  - `optimizer.py`: **92%**, `db.py`: **92%**, `main.py`: **92%**, `simulator.py`: **91%**
  - `orchestrator.py`: **87%**

---

## 2. Comparative 12-Case Benchmark (`python benchmarks/run_benchmark.py`)

Evaluated across 12 synthetic microservice outage scenarios covering spatio-temporal lag traps, shadow dependencies, retry storms, multi-path cascades, and 3 adversarial prompt-injection decoys:

| System / Baseline | Root-Cause Accuracy | Hits / Total | Prompt-Injection Block Rate | MILP Optimal Rate | Mean Latency |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **FAULTLINE (Lag-Aware + Chaos Twin)** | **100.0%** | **12 / 12** | **100% (3 / 3)** | **100% (12 / 12)** | **97.5 ms** |
| Single-Pass Topology Heuristic | 91.7% | 11 / 12 | N/A | N/A | — |
| Naive Error-Count Baseline | 0.0% | 0 / 12 | N/A | N/A | — |

---

## 3. Frontend Production Build

- **Command:** `cd frontend; npm run build` (`tsc -b && vite build`)
- **Result:** **0 TypeScript errors, 0 Vite build errors** in `4.99s` (`1587` modules transformed; JS `285.97 kB`, CSS `6.23 kB`).

---

## 4. Live Gemini API Smoke Check

- **Test:** Called `llm_router.synthesize_text(..., mode_override="gemini")` with `GEMINI_API_KEY` present in the local environment.
- **Observed Outcome:** The `google-genai` call returned `ClientError` in the local environment, triggering the circuit breaker cleanly and falling back to `deterministic-neuro-symbolic` (`rule-synthesis-v1`, `fallback_used=True`, `latency_ms=1.0`). Live cloud inference therefore remains unverified in this environment and is explicitly documented in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).

---

## 5. Live Headless Chromium Browser Verification

- **Engine:** Playwright-Core driving local Chromium 1243 against live `uvicorn` (`127.0.0.1:8000`) and Vite (`127.0.0.1:5173`) servers.
- **Console Errors:** `0`
- **Page Errors:** `0`
- **Failed HTTP Requests (`>= 400`):** `0`
- **Verified User Journeys:**
  - Scenario 1 (`ws-kestrel-cascade`): Initial Drift `100 / 100`, Retry Amplification `64x` -> Investigation confirmed `vault-ledger-db` and avoided `edge-gateway` lag trap -> Chaos Twin rendered Availability & p99 curves -> Approving MILP patch dropped live Drift to `42 / 100`, Retry Amplification to `4x`, and Audit Chain verified `CHAIN INTACT`.
  - Scenario 2 (`ws-kestrel-shadow-bypass`): Verified `instruction_override` and related quarantined threats in Artifact Inspector and confirmed `fx-pricing-engine`.
  - Scenario 3 (`ws-kestrel-recovery-drill`): Triggered controlled crash + LLM outage drill -> verified `Controlled Crash Captured` banner -> clicked `Resume From Checkpoint` -> completed with `[REUSED]` checkpoints and live WebSocket stream events.
  - Benchmarks & MCP Lab: Verified 12-case comparative visualization, executed live `POST /mcp/rpc` `tools/list`, and verified Dark Mode (`data-theme="dark"`).
