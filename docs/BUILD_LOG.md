# TradePilot build log (simple language)

This file tracks what was built in each phase, in plain words.
The full blueprint is in "Trade pilot README.md" (Sections 0-31).

---

## Phase 0 - Setup (done)

What we built:
- The repo already had a working prototype core (pricing, policy,
  catalog, PII masking, pipeline, API, owner console, tests).
  Phase 0 did NOT rebuild any of that.
- Added the missing setup pieces: Makefile, .dockerignore,
  hardened docker-compose (postgres + redis + healthchecks),
  non-root user in Dockerfile, fuller .env.example.
- Fixed git tracking of the UI folder to lowercase `ui/`
  (matters for Linux CI and Streamlit Cloud).
- Removed the duplicate "README phase 0.md"
  (identical to tracked README.md).

Files added or changed:
- Added: Makefile, .dockerignore, docs/BUILD_LOG.md (this file).
- Changed: Dockerfile (non-root appuser), docker-compose.yml
  (redis service, healthchecks, restart policies),
  .env.example (APP_SECRET, ADMIN_API_KEY, LLM prices,
  webhook secrets, mail vars, SELLER_TRN, REDIS_URL).
- Changed: tests/test_pricing.py (added the exact two-line
  totals test from blueprint Section 8.3).

How to run and check it:
- `py -m pytest -q` -> 16 passed.
- `py -m ruff check src tests` -> clean.
- `docker compose up -d --build`, then open
  http://localhost:8000/health -> {"status": "ok"}.
- `docker compose down` to stop.

What was tested (and what was NOT executed yet):
- Tested: 16 unit/API tests, all passing with Mock (rule-based)
  extractor. No real LLM, no network, no cost.
- Not executed yet: eval suite (Phase 3), real channels,
  PostgreSQL persistence (schema exists, wiring is Phase 1+).

Enhancements added and why:
- None beyond the blueprint. Only missing setup files were added.

Known limitations and risks:
- Python here is 3.14 while the image and CI use 3.12.
  Code targets 3.10+ syntax so this is low risk, but CI (3.12)
  is the reference until the image is aligned.
- requirements.txt currently only lists `streamlit`, so the
  Docker image cannot `pip install -e .` (same as before;
  fixed properly with dependencies in Phase 1).

What changed compared to the previous phase:
- Nothing before this: this is the first logged phase.
- Starting point: prototype core already present and green.
