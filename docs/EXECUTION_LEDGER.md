# FAULTLINE — Execution Ledger

| Milestone | Scope | Git Commit | Verification Evidence |
| :--- | :--- | :---: | :--- |
| **M1** | Git init, foundational research (`RESEARCH.md`), vision, architecture, ADRs, brand SVGs | `cf2d84e` | Verified Python 3.14.7, Node v22.23.1, core imports (`IMPORTS_OK`). |
| **M2** | SQLite WAL ORM, Alembic migration, RBAC/sanitizer/audit, seed generator, multimodal ingestion | `fcbe7ed` | `alembic upgrade head` passed (`ALEMBIC_OK`); OpenCV PNG box detection + SVG + sanitizer verified. |
| **M3** | 3-layer drift engine (6 classes), lag-aware causal RCA, Chaos Twin, PuLP MILP optimizer | `2ba3e21` | Smoke test verified 6/6 drift classes, `64x` retry storm, `vault-ledger-db` RCA, MILP `Optimal`. |
| **M4** | Dual-engine LLM router, 6-agent council, checkpoints, PROV-AGENT, approvals, webhooks, MCP server, FastAPI API, benchmark | `17d2587` | 12-case benchmark (`100%` vs `0%` naive); FastAPI E2E smoke check across Scenarios 1–3 + MCP. |
| **M5** | React 19 + TypeScript + Vite 6 Swiss-Seismograph UI (5 views, light/dark, SVG charts) + egress-deny loop | `6da333f` | `tsc -b && vite build` passed with 0 errors (`285.04 kB` JS). |
| **M6** | 21-test `pytest` suite, Dockerfiles/compose, live Gemini smoke check, independent Adversarial Review + fixes | `7a8b526` | `pytest --cov=faultline`: **21 passed** (`89%` coverage); `npm run build` 0 errors; 12-case benchmark `100%` (`97.5ms` mean). |
| **M7** | Live Playwright Chromium verification, 6 screenshots, final documentation, scorecard & handover | *final commit* | Live Chromium E2E across all 5 tabs, 3 scenarios, light/dark modes (`0` console errors, `0` failed requests); final `pytest` & `npm run build` green. |
