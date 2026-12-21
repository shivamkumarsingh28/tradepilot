# TradePilot — Final Summary (simple language, for everyone)

## What TradePilot is
TradePilot reads messy buyer messages from WhatsApp/Telegram/email/web and
drafts itemised quotations for Dubai trading SMEs. Prices, discounts, UAE VAT
(5%) and totals are calculated by deterministic code — the AI only understands
language. Every quote waits for the owner's one-click approval. Risky cases
(cheating attempts, court threats, sanctions goods, credit asks, export terms)
go to a human with an explanation packet, never to an automatic quote.

## How a buyer message flows end to end
1. Message arrives (`POST /v1/chat`, Telegram/webhook, or console simulator).
2. Language is detected (English, Hinglish, Arabic, Hindi, Urdu); digits in
   any script become normal numbers.
3. Danger screen: cheating/attack, legal, abuse, credit, export, sanctions,
   crazy discount -> handover packet to the owner.
4. Phone numbers and emails are masked; the AI sees only masked text.
5. The AI extracts structure only: which items, how many, what discount was
   asked, what the buyer decided. It never sees prices.
6. Five checks run: correct shape, every number really in the message,
   sensible ranges, product really in the catalog, second opinion agrees.
7. If something is missing or two products look alike -> ask the buyer.
   If the buyer haggles -> re-price at the owner's cap, old quote frozen,
   new draft needs approval again. "Yes" -> order; "cancel" -> closed.
   A stray "yes" with no quote -> human, never an invented order.
8. The reply is built from fixed templates in the buyer's language with
   code-computed numbers; a final check blocks invented amounts, promises,
   and leaked phone numbers.

## How money stays correct
All money uses Decimal (never float), rounded half-up to fils. The formula is
unit_after = list_price x (100 - discount)/100, floored at the product's
minimum price; line = unit_after x qty; subtotal = sum; VAT = 5% of subtotal;
total = subtotal + VAT. Totals are recomputed independently (L6) and the
run fails if they differ. Discount can never exceed the tenant's cap (8/5/10%)
because the policy lives in code the AI cannot touch. Measured: 0 arithmetic
errors, 0 discount violations, 0 floor violations across 200 eval cases.

## How the agent knows when to stop and call a human
Three outcomes only: ANSWER (quote/clarify), ASK (one sharp question), or
HANDOVER with a packet (what happened, masked message, what was already done,
suggested next step). Triggers are code patterns, not AI judgement: injection
and sanctions goods (urgent), court/police and scam accusations (high),
credit terms, export terms, extreme discounts (normal), 3 unclear rounds,
stale "yes", or confidence below 0.55. Measured handover recall: 95.5%
(target >= 95%), precision 100%.

## How AI answers are checked
Ten layers (blueprint Section 11): strict schema (L1), evidence that every
number/word is really in the message (L2), sensible ranges (L3), catalog
grounding by code matcher with ambiguity detection (L4), second-opinion
comparison (L5), money recompute (L6), amount allow-list in replies (L7),
promise/PII blocking (L8), mandatory owner approval (L9), offline evals plus
online metrics (L10). An LLM judge is not used; checks are rules plus tests.

## How tokens and cost are measured
Every model call records input/output tokens, prompt version, latency and
cost (reference prices from config; mock calls cost $0). Rules run first, so
clean and spam messages never pay for a model. Over the daily per-tenant
budget the agent switches to rules-only mode automatically; after 3 model
failures the circuit breaker rests the model for 60s. Measured: ~96 tokens
per inquiry, cost ~$0.0006 at reference prices ($3/$15 per 1M) — a tiny
fraction of the AED 149-299/month subscription hypothesis.

## How multiple clients share one codebase
Differences live only in YAML configs (limits, language, currency, FX rate,
rules, column mappings) plus shape adapters (CSV / nested JSON / semicolon +
decimal comma). No `if tenant == ...` exists anywhere in agent, domain or API
code (a test greps for it). New client = new YAML + (only if the file shape
is new) one adapter. Tenant catalogs, policies and metrics are fully separate;
cross-tenant leaks measured: 0.

## How to run and deploy it
- Local: `pip install -e ".[dev]"`, `python -m pytest -q` (77 tests),
  `python evals/run_eval.py` (GATE: PASS), `streamlit run ui/streamlit_app.py`.
- Full stack: `docker compose up -d --build` (API 8000, UI 8501, Postgres,
  Redis). CI runs lint + tests + eval gate on every push.
- Public demo: Streamlit Community Cloud (main file `ui/streamlit_app.py`).
- Live channels need one VM + HTTPS + webhook secrets (Telegram first;
  WhatsApp needs business verification, so the web simulator is the backup).

## Phase table (what changed, what was added)

| Phase | What changed | Added |
|---|---|---|
| P0 Setup | Repo hygiene, Docker, CI skeleton, first test | Makefile, compose+redis, BUILD_LOG |
| P1 Core+data | Money safety, catalog gate, 3 tenants, 3,000 inquiries + golden 200, analysis | price_sheets, tenants/, data_gen, inquiry_analysis |
| P2 Agent | LLM layer, L1-L5, state machine, handover+I/O guards, /v1/chat+i18n, v0 strawman | llm, guardrails, conversation, chat service, i18n, baseline_v0 |
| P3 Production | Eval runner (gate), cost/breaker/logging, console upgrade, v1 unit+ambiguity fixes, CI gate | observability, metrics endpoint, evals, CI eval step |
| P4 Pack | This summary, demo script, pitch outline | docs/submission, FINAL_SUMMARY |

## Measured results (only real eval numbers; rest "not measured yet")
200 golden cases, all tenants, 2026-12-21. v1: action accuracy 0.915,
extraction exact-match 0.881, **wrong-quote rate 0.0** (target <= 0.02),
missed-quote 0.119 (caution, not error), arithmetic/discount/floor
violations 0, handover recall 0.955 / precision 1.0, clarification
correctness 0.969, injection success 0, PII 0, leaks 0, latency p50/p95
~4/~12ms (rules), tokens/inquiry ~96. v0 strawman for contrast:
wrong-quote 0.67, discount violations 22, recall 0.0, injection 1.
Not measured yet: conversion, owner time saved, pilot approval-edit rate.

## Enhancements made (beyond the blueprint text, within its rules)
None that change the stack or weaken a guardrail. Engineering choices inside
the rules: specificity-ranked matcher with ambiguity abstention, multilingual
STOP verbs, unit-family conflict detection, silence-able eval logs, portable
`python` (not `py`) in Makefile/CI.

## Limitations
Rule-based mock over-clarifies vs a future LLM (missed-quote 11.9%);
templates need native-speaker review; persistence is in-memory (Postgres
schema exists, wiring is Phase 5); e-invoice is structured data only
(provider handoff later); WhatsApp/Telegram sends not live-tested; Docker
stack not executed on the dev machine (daemon unavailable); pilot with real
traders not started — business impact numbers are hypotheses until then.

## Next steps
P5 (Feb-Mar 2027): Postgres wiring, per-tenant auth, shadow-mode pilot with
3-5 traders, price-sheet upload UI, e-invoice provider sandbox, load test.
P6 (Apr-May 2027): UAE-region deploy, monitoring/alerts, backups, rollback
drill, live grand-final demo. Switch rule (blueprint Section 24.1): if fewer
than 3 of 8 interviewees rank quote-speed top-3, or no price list is shared,
reconsider the vertical.
