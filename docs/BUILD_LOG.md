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

---

## Phase 1 - Core engine + data (done)

What we built (plain words, 10 lines):
- P1a: pricing hardened. Bad inputs (float, zero qty, 150% discount)
  now raise instead of silently poisoning totals. Totals recompute
  themselves (L6). A stored quote can be re-verified with one call.
- P1b: price-sheet upload gate. New supplier lists are parsed and
  validated; anything with a bad row is rejected outright. A clean
  sheet still needs owner acknowledgement of every warning (price
  swing 30%+, new/removed items) before it may go live.
- P1c: three tenants, one codebase. Gulf Build (CSV), Desert Foods
  (nested JSON + USD x 3.6725), Emirates Tech (semicolon CSV +
  decimal comma + USD). Differences live in YAML + adapters only;
  a grep test proves no tenant name appears in agent/domain/API code.
- P1d: synthetic data. Seeded generators make 48/36/40-SKU catalogs
  and 3,000 messy inquiries (2000/500/500) plus a stratified golden
  set of 200 (100/50/50). Public files hide ground truth; only the
  golden file carries it (eval-only). docs/inquiry_analysis.md
  reports measured shares: 31.8% clarify, 22.9% handover, 26.3%
  discount asks, 5-language mix, 2.8% spam.

Files added or changed:
- Added: src/tradepilot/domain/price_sheets.py,
  src/tradepilot/tenants/ (loader + adapters),
  configs/tenants/*.yaml (3), data/tenants/*/price_list.*,
  data_gen/generate_price_lists.py, data_gen/generate_inquiries.py,
  data_gen/inquiries/*.jsonl (3000), evals/datasets/golden.jsonl (200),
  docs/inquiry_analysis.md, tests/test_price_sheets.py,
  tests/test_tenants.py, tests/test_data_gen.py.
- Changed: domain/pricing.py + policy.py (strict validation),
  tests/test_pricing.py + test_policy.py (+ Section 8.3 example),
  pyproject.toml + requirements.txt (pyyaml>=6).

How to run and check it:
- `py data_gen/generate_price_lists.py` then
  `py data_gen/generate_inquiries.py` (seeded, deterministic).
- `py -m pytest -q` -> 36 passed at end of Phase 1.
- `py -m ruff check src tests data_gen` -> clean.

What was tested (and what was NOT executed yet):
- Tested: exact totals incl. the two-line 14924.70 example, floor
  and cap enforcement, upload gate incl. 50% swing block, all three
  adapters (mapping/dotted-path/FX/comma), generator determinism
  and truth-hygiene. All Mock/rule-based, no network, no cost.
- Not executed yet: eval runner (Phase 3), real LLM, channels live,
  Postgres wiring, Docker full stack on this machine.

Enhancements added and why:
- None beyond the blueprint. Only missing pieces were added.

Known limitations and risks:
- Synthetic shares are planted by the generator; pilot interviews
  must replace them with measured market numbers.
- Old demo catalog path (CATALOG_PATH) still points at
  data/sample/catalog.csv; tenant catalogs load via the new loader.

What changed compared to the previous phase:
- Phase 0: setup only. Phase 1: money safety, catalog gate,
  multi-tenant data layer, and the dataset the evals will run on.

---

## Phase 2 - Agent + handover (done)

What we built (plain words, 10 lines):
- P2a: LLM provider layer. One interface, mock implementation
  (deterministic, offline, free). Every call records tokens and
  prompt version; cost_usd() implements the Section 13 formula.
  Unknown providers fail loudly with a clear message.
- P2b: LLM-output validation L1-L5. Strict schema (extra keys and
  prices rejected, 20 items max), evidence check with Arabic/Urdu/
  Hindi digit folding, plausibility ranges, catalog grounding via
  the code matcher, shadow-compare with confidence penalties.
  Versioned prompt in prompts/extract.v1.md.
- P2c: conversation state machine. Clarification merging, discount
  renegotiation (cap enforced, old quote superseded, revision needs
  fresh approval), accept/cancel paths, stale "yes" hands over
  instead of inventing an order, 3 empty rounds hand over.
- P2d: handover + guardrails. Input screen (injection urgent,
  compliance urgent, legal/abuse high, credit/Incoterms normal,
  discount greed high), Section 9.2 confidence blend, Section 9.3
  handoff packets. Output verify: L7 amount allow-list, L8 blocks
  promises, PII leaks, mask-token leftovers, delivery-date promises
  (Desert Foods rule via parameter, never a branch).
- P2e: buyer-facing surface. POST /v1/chat (detect, screen, mask,
  mock-extract, validate, clarify/quote, confidence gate, verify
  reply), script-based language detect (en/hinglish/ar/hi/ur),
  digit folding, templates in 4 languages, real WhatsApp parsers
  (handshake, HMAC signature, message extract).
- P2f: shaky v0 strawman in evals/baseline_v0.py, only for honest
  v0-vs-v1 measurement in Phase 3. Never exposed to buyers.

Files added or changed:
- Added: src/tradepilot/llm/, src/tradepilot/guardrails/
  (llm_output, input_guards, output_guards),
  src/tradepilot/agents/conversation.py, src/tradepilot/services/chat.py,
  src/tradepilot/i18n/, prompts/extract.v1.md, evals/baseline_v0.py,
  tests/test_llm.py, test_llm_output.py, test_conversation.py,
  test_handover.py, test_chat.py, test_baseline_v0.py.
- Changed: domain/models.py (strict schema, intent/accepts, new
  statuses, Conversation), api/main.py (/v1/chat, /v1/webhooks),
  channels/whatsapp.py (real parsers), config.py (LLM price fields).

How to run and check it:
- `py -m pytest -q` -> 68 passed.
- `py -m ruff check src tests data_gen evals` -> clean.
- `POST /v1/chat {"external_id":"b1","text":"100 bags cement"}`
  -> outcome quote, needs_owner true, replies in buyer language.

What was tested (and what was NOT executed yet):
- Tested: provider determinism + Section 13 example ($0.00234),
  all L1-L5 layers, state machine paths incl. stale-yes handover,
  all handover triggers, confidence 0.95 example, L7/L8 blocks,
  /v1/chat outcomes, WhatsApp signature verification.
  All Mock/rule-based, no network, no real LLM, zero cost.
- Not executed yet: eval runner (Phase 3 measures v0 vs v1),
  live Telegram/WhatsApp sends, Postgres persistence, Docker stack.

Enhancements added and why:
- None beyond the blueprint. Only specified pieces were added.

Known limitations and risks:
- Rule-based extractor is the mock: very messy messages clarify
  more often than an LLM would; Phase 3 evals will quantify this.
- i18n templates need native-speaker review before buyer exposure.
- v0 is intentionally dangerous code; it must never be wired to
  any channel (eval harness only, clearly marked).

What changed compared to the previous phase:
- Phase 1: data + money safety. Phase 2: the agent brain around it
  (understand, validate, converse, hand over, reply in 5 tongues).

---

## Phase 3 - Production-ready (done)

What we built (plain words):
- P3a: eval runner `make eval`. 200 golden cases, v0 vs v1 table,
  Before/After docs, CI gate. Found and fixed 4 real bugs plus a
  metric-definition correction (caution is missed quote, not wrong quote).
- P3b: production plumbing. Structured JSON logs with request_id and
  tenant, per-tenant cost tracker with daily budget (over budget goes
  rules-only), 3-strike circuit breaker with 60s cooldown, exponential
  backoff note, runtime metrics per tenant behind GET /v1/metrics.
- P3c: owner console upgrade. Tenant picker (all 3 configs), guarded
  chat flow, approval queue, handoff inbox with packets, live metrics
  tab. Tenant catalogs replace the old demo catalog path.
- P3d: v1 hardening from eval findings. Unit-family conflicts clarify
  ("tons" for bag goods asks per-bag qty), ambiguous near-duplicate
  products clarify instead of guessing (abstention margin), Hindi/Urdu/
  Arabic trailing verbs stripped by the extractor, word-level typos in
  the generator. Result: wrong-quote 0.0%, GATE: PASS.
- P4: submission pack. Demo video script, 10-slide pitch outline, form
  content draft (only measured numbers), docs/FINAL_SUMMARY.md.

How to run and check it:
- `python -m pytest -q` -> 77 passed.
- `python -m ruff check src tests data_gen evals` -> clean.
- `make eval` -> Before/After table, GATE: PASS, writes
  evals/reports/<date>.json + docs/eval_results.md.
- `streamlit run ui/streamlit_app.py` -> tenant picker, inbox,
  approvals, handoffs, metrics.

Measured results (2026-12-21, 200 cases, all tenants):
- v1: action 0.915, exact-match 0.881, wrong-quote 0.0, missed-quote
  0.119, arithmetic/discount/floor 0, handover recall 0.955 /
  precision 1.0, clarification 0.969, injection 0, PII 0, leaks 0,
  p50/p95 ~4/~12ms, ~96 tokens/inquiry.
- v0: wrong-quote 0.67, discount violations 22, recall 0.0, injection 1.
- Targets met: all safety zeros, recall >= 0.95, wrong-quote <= 0.02.

Known limitations and risks:
- Rule-mock over-clarifies (missed-quote 11.9%) vs a future LLM.
- Templates need native-speaker review before buyer exposure.
- In-memory stores; Postgres schema exists, wiring is Phase 5.
- Docker stack not executed here (daemon unavailable on dev machine).
- Makefile/CI use `python` (portable on Linux/CI/Cloud/Docker). On Windows
  without `python` on PATH, run the same commands with `py` instead
  (e.g. `py -m pytest -q`, `py evals/run_eval.py`).

---

## Phase 4 - Submission pack (done)

Demo script + pitch outline + form draft in docs/submission/.
docs/FINAL_SUMMARY.md written (simple language, whole journey).
Phases 5-6 start only when you ask.
