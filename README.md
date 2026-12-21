# mahyrAI Enterprise

Internal **Hybrid QA Automation & AI Harness** platform built for multiple QA squads and products.

## Phase 0 — Foundation & Multi-Tenant Core
- **Multi-tenant from Day 1:** Shared schema with `workspace_id`, `resolve_workspace()` choke point, and strict anti-IDOR checks.
- **Startup Orphan Recovery:** Automatically marks orphaned `"running"` runs and AI sessions as `"error"` on server startup.
- **Clean Modular Layout:**
  - `app/` — FastAPI web/API, core multi-tenant DB, engine, evidence, and AI modules
  - `cli/` — CLI runner sharing the same DB/evidence pipeline
  - `frontend/` — Modular dark-theme UI (`#0b0f14` / `#34d0c3`)
  - `unit_tests/` — Platform unit & integration tests
  - `tests/` — QA automated tests / `pytest` escape hatch
  - `plugins/` — Optional internal utilities boundary (isolated from core)

## Quick Start
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
```
