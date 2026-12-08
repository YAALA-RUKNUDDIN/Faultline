# FAULTLINE — Implementation Plan & Dependency Graph

## Dependency DAG

1. **Foundation (`M1`)**: Git init, `.gitignore`, `pyproject.toml`, `alembic.ini`, brand SVGs, core architecture & research docs.
2. **Core Infrastructure (`M2`)**: `config.py` -> `models/schemas.py` -> `models/db.py` + `alembic/` -> `security/*` -> `seeds/generator.py` -> `ingestion/*`.
3. **Analytical Engines (`M3`)** (depends on `schemas.py`):
   - `engine/drift.py` (3-layer graph diff)
   - `engine/causal.py` (lag-aware causal DAG)
   - `engine/simulator.py` (Chaos Twin)
   - `engine/optimizer.py` (PuLP MILP)
4. **Orchestration, Automation, MCP & REST API (`M4`)** (depends on `M2` + `M3`):
   - `llm/router.py`
   - `agents/contracts.py` -> `agents/provenance.py` -> `agents/roles.py` -> `agents/orchestrator.py`
   - `automation/patches.py`, `automation/approvals.py`, `automation/webhooks.py`
   - `mcp_server/server.py`
   - `api/routes_*.py` + `main.py`
5. **Frontend Workbench (`M5`)** (depends on `M4` API contracts):
   - Vite + React 19 + TypeScript setup -> `design-system.css` -> `api/client.ts` + `types/domain.ts` -> 6 interactive views -> production build check.
6. **Verification, Benchmarking & Adversarial Review (`M6`)**:
   - Comprehensive `pytest` suite across all subsystems + E2E scenarios
   - `benchmarks/run_benchmark.py` (12 scenarios vs 2 baselines)
   - Docker configuration (`Dockerfile.backend`, `Dockerfile.frontend`, `docker-compose.yml`)
   - Independent code & security review pass + fixes
7. **Live Browser Verification & Handover (`M7`)**:
   - Live server + browser subagent inspection, screenshots saved in `docs/screenshots/`, UI polish, final documentation (`TEST_REPORT.md`, `SECURITY.md`, `API_SPECIFICATION.md`, `DEMO_GUIDE.md`, `KNOWN_LIMITATIONS.md`, `HANDOVER.md`, `README.md`).
