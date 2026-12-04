# TradePilot

**An autonomous quotation agent for wholesale trading SMEs in Dubai.**
It reads buyer inquiries from chat and email, clarifies missing specs, prices itemised quotes with mandatory 5% UAE VAT, negotiates strictly inside hard-coded discount limits, and sends nothing until the business owner approves with one click.

> Built for the **Create AI Agents Championship** (Dubai Chamber of Digital Economy), Business category.
> **Status: early prototype.** The quoting engine, policy guardrails, PII masking, approval flow, API, owner console and database schema are implemented and tested. LLM extraction, live channel integrations and persistence are in progress (see [Roadmap](#roadmap)).

**Links:** Live demo: `[add Streamlit URL]` · Demo video: `[add link]` · Pitch deck: `[add link]`

---

## Table of contents
1. [The problem](#the-problem)
2. [What TradePilot does](#what-tradepilot-does)
3. [How it works](#how-it-works)
4. [Safety and guardrails](#safety-and-guardrails)
5. [System design](#system-design)
6. [Data model](#data-model)
7. [Tech stack](#tech-stack)
8. [Repository structure](#repository-structure)
9. [Quick start](#quick-start)
10. [API reference](#api-reference)
11. [Deployment](#deployment)
12. [Testing](#testing)
13. [Validation plan and metrics](#validation-plan-and-metrics)
14. [Business model](#business-model)
15. [Compliance notes](#compliance-notes)
16. [Roadmap](#roadmap)
17. [Limitations](#limitations)
18. [License](#license)

---

## The problem

Dubai is a trading hub, and many distributors and wholesalers still run sales through WhatsApp, email and Telegram. Inquiries arrive unstructured ("need 500 bags cement and 200 rebar by Thursday, 12% off?"). A person has to find the right products, check price lists and stock, calculate totals with VAT, decide on a discount, write the quote, and remember to follow up.

**Hypotheses we are validating with pilot businesses (not yet measured):**
- Owners and sales staff spend roughly 8 to 12 hours a week on manual quoting and follow-up.
- Slow replies and forgotten follow-ups cost a meaningful share of deals (our working estimate is up to ~30%).
- Typical quote turnaround is many hours; the goal is minutes.

These figures come from early conversations and will be replaced with measured numbers from the pilot. See [Validation plan](#validation-plan-and-metrics).

## What TradePilot does

| Step | What the agent does |
|---|---|
| 1. Ingest | Receives buyer messages (Telegram live in demo; WhatsApp and email adapters planned). |
| 2. Protect | Masks phone numbers and emails before any model sees the text. |
| 3. Understand | Extracts products, quantities and the discount request from messy text. |
| 4. Clarify | Asks the buyer for any missing or ambiguous specification. |
| 5. Price | Looks up the owner's price sheet and calculates itemised totals **in code**, with 5% UAE VAT. |
| 6. Negotiate | Applies the owner's discount policy: accept within the limit, counter at the cap, escalate if far above. |
| 7. Approve | Puts the draft in an owner approval queue. One click to approve or reject. |
| 8. Send | Dispatches the approved quote and schedules follow-up (follow-up scheduler is on the roadmap). |

## How it works

```mermaid
flowchart LR
    B[Buyer on WhatsApp / Telegram / email] --> CH[Channel adapter]
    CH --> API[FastAPI service]
    API --> M[PII masking]
    M --> X[Extractor<br/>rule-based now, LLM planned]
    X --> C[Catalog matcher]
    C --> P[Discount policy<br/>hard-coded limits]
    P --> PR[Pricing engine<br/>Decimal math + 5% VAT]
    PR --> Q[Draft quote]
    Q --> OWN{Owner approval<br/>Streamlit console}
    OWN -- approve --> S[Send to buyer]
    OWN -- reject --> R[Closed]
    X -. questions .-> B
```

**Key design principle: the model understands language; code handles money.** The language model (when enabled) only turns masked text into a structured inquiry. It never sees prices, never calculates totals, and never decides a discount. Prices, VAT, price floors and discount limits are deterministic code covered by tests.

## Safety and guardrails

| Risk | Control |
|---|---|
| Wrong prices or arithmetic | Decimal math, ROUND_HALF_UP to fils, unit tests with exact expected totals. The LLM never computes prices. |
| Over-discounting | `DiscountPolicy` in code: accept within the cap, counter at the cap, escalate above the escalation threshold. A per-product price floor can never be breached. |
| Sending something unapproved | Every quote needs owner approval. The approval requirement is not configurable. |
| Personal data exposure | Phone numbers and emails are masked before extraction; the token-to-original vault stays server-side. |
| Prompt injection from buyers | Buyer messages are treated as untrusted data. The model output is a strict schema (items, quantities, discount %), and nothing it says can change prices or policy. |
| Catalog leakage | Price sheets live in the database. Only matched SKUs are priced by code; the model is never given the catalog. |
| Data retention | Conversation logs are purged after 30 days (`jobs/retention.py`, daily job). |
| Accountability | Append-only `audit_log` and `approvals` tables (schema ready). |

## System design

**Components**

- **Channel adapters** (`channels/`): Telegram parser and sender implemented; WhatsApp Cloud API and email planned.
- **API service** (`api/`): FastAPI. Webhooks, inquiry intake, quote listing, approve/reject.
- **Agent pipeline** (`agents/`): orchestrates mask, extract, match, policy, price, draft, approval gate. The extractor is pluggable (`RuleBasedExtractor` today, `LLMExtractor` next).
- **Domain core** (`domain/`): models, catalog matching, discount policy, pricing. Pure Python with no I/O, so it is easy to test and reuse from both the API and the UI.
- **Security** (`security/`): PII masking and restoring.
- **Owner console** (`ui/streamlit_app.py`): inbox simulator, approval queue, catalog view.
- **Storage**: prototype uses an in-memory store; the PostgreSQL schema is in `db/schema.sql`.

**Quote state machine:** `NEEDS_CLARIFICATION` or `PENDING_APPROVAL` → `APPROVED` → `SENT`, or `REJECTED`.

**Why a deterministic core with a thin agent layer:** for a money-handling workflow, correctness and auditability matter more than autonomy for its own sake. The agent autonomously does the slow, repetitive work (reading, matching, drafting, clarifying) and a human only makes the final commercial decision.

## Data model

Main tables (see `db/schema.sql`):

`tenants`, `discount_policies`, `products`, `price_sheets`, `buyers`, `contact_vault`, `inquiries`, `messages`, `quotes`, `quote_lines`, `approvals`, `follow_ups`, `audit_log`.

Notable choices: contact details are stored encrypted in `contact_vault` and referenced by token elsewhere; `messages` holds only masked text and is purged after 30 days; money columns are `NUMERIC`, never floats.

## Tech stack

| Layer | Choice |
|---|---|
| Language | Python 3.10+ |
| API | FastAPI + Uvicorn |
| Owner console / demo UI | Streamlit |
| Validation and models | Pydantic v2 |
| Database (planned wiring) | PostgreSQL 16 |
| LLM (planned) | Provider-agnostic adapter; structured JSON output on masked text |
| Channels | Telegram (demo), WhatsApp Cloud API and email (planned) |
| Tests and CI | pytest, Ruff, GitHub Actions |
| Packaging | Docker, Docker Compose |

## Repository structure

```
tradepilot/
├── README.md
├── LICENSE
├── pyproject.toml            # package, dev and optional llm extras, pytest and ruff config
├── requirements.txt          # used by Streamlit Community Cloud
├── Dockerfile
├── docker-compose.yml        # api + ui + postgres
├── .env.example
├── .github/workflows/ci.yml  # ruff + pytest on every push
├── data/sample/
│   ├── catalog.csv           # sample price sheet (demo data)
│   └── sample_inquiries.json
├── db/schema.sql             # PostgreSQL schema
├── src/tradepilot/
│   ├── config.py
│   ├── domain/               # models, catalog, policy, pricing
│   ├── security/pii.py       # masking
│   ├── agents/               # extractor + pipeline (orchestrator)
│   ├── channels/             # telegram, whatsapp (planned)
│   ├── api/main.py           # FastAPI app
│   └── jobs/retention.py     # 30-day log purge
├── ui/streamlit_app.py       # owner console
└── tests/                    # pricing, policy, PII, pipeline, API, retention
```

## Quick start

```bash
git clone https://github.com/<your-username>/tradepilot.git
cd tradepilot
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env

# Owner console (demo mode, no external services needed)
streamlit run ui/streamlit_app.py

# API (separate terminal)
uvicorn tradepilot.api.main:app --reload --port 8000

# Tests
pytest -q
```

**Try it:** in the console, process this message:

> Hi, need 500 bags cement and 200 pcs 12mm rebar by Thursday. Can you do 12% discount? Call me on +971 50 123 4567

You will see the phone number masked, both items matched, the 12% request countered at the 8% cap, VAT added, and a draft waiting for approval.

## API reference

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness check |
| POST | `/inquiries` | Body `{"text": "..."}`. Creates a draft quote |
| POST | `/webhooks/telegram` | Telegram update webhook |
| GET | `/quotes?status=PENDING_APPROVAL` | List quotes (owner, `X-API-Key`) |
| POST | `/quotes/{id}/approve` | Approve (owner, `X-API-Key`) |
| POST | `/quotes/{id}/reject` | Reject (owner, `X-API-Key`) |

```bash
curl -X POST localhost:8000/inquiries -H "Content-Type: application/json" \
  -d '{"text":"100 bags cement, 10% discount please"}'
```

Set `OWNER_API_KEY` in `.env` to protect the owner endpoints.

## Deployment

**Phase A: local.** Steps in [Quick start](#quick-start).

**Phase B: public demo on Streamlit Community Cloud (fastest, free).**
1. Push the repo to GitHub.
2. In Streamlit Community Cloud, create an app from the repo: branch `main`, main file `ui/streamlit_app.py`. Dependencies come from `requirements.txt`.
3. Add any secrets in the app settings (not in the repo).
4. Share the resulting URL in the project form.

Demo mode imports the core library directly, so it works without the API. Streamlit cannot receive webhooks, so live Telegram/WhatsApp needs Phase C.

**Phase C: full stack on one VM with Docker Compose.**
1. Provision a VM (any cloud; a UAE region is recommended for data residency) and install Docker.
2. `cp .env.example .env` and fill in secrets.
3. `docker compose up -d --build` (API on 8000, UI on 8501, PostgreSQL initialised from `db/schema.sql`).
4. Put a reverse proxy with HTTPS in front (Caddy or Nginx).
5. Register the Telegram webhook: `https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://<your-domain>/webhooks/telegram`.

**Phase D: hardening.** Managed PostgreSQL with backups, secrets manager, per-tenant auth, rate limiting, monitoring and alerts, scheduled retention job.

## Testing

15 automated tests cover exact VAT totals, price floors, stock and MOQ warnings, every discount-policy branch, PII masking round trip, the end-to-end inquiry-to-approval flow, API behaviour and the 30-day purge. CI runs Ruff and pytest on every push.

```bash
pytest -q
```

## Validation plan and metrics

We measure, per pilot business, a baseline before the agent and the same metrics after:

| Metric | How measured |
|---|---|
| First-response time | Message timestamp to first reply |
| Quote turnaround | Inquiry received to approved quote sent |
| Quote accuracy | Arithmetic and policy errors found in audits (target: none, by construction) |
| Approval edit rate | Share of drafts the owner changes before approving |
| Follow-up coverage | Share of quotes followed up on time |
| Staff time | Hours per week spent on quoting (self-reported and logged) |
| Conversion | Quotes accepted / quotes sent |

**Targets (hypotheses):** quote turnaround from hours to minutes; zero arithmetic or policy-limit errors; recover the majority of inquiries that are currently dropped.

## Business model

Monthly subscription for trading businesses, with pricing to be tested in the pilot (working range **AED 149 to 299 per month**, tiered by inquiry volume and number of users). Later options: setup fee for catalog onboarding, partner pricing for accounting and PRO firms that manage many clients.

## Compliance notes

- **Data protection:** designed around UAE PDPL principles: data minimisation (PII masked before models), purpose limitation, retention limit (30 days for logs), and deletion on request. Not yet independently audited.
- **VAT:** quotes include 5% UAE VAT.
- **E-invoicing:** out of scope for the prototype. UAE e-invoicing is being phased in; the planned approach is to prepare structured invoice data and hand it to an accredited provider rather than issue e-invoices directly.
- **WhatsApp:** the agent is a business-function bot (quotes and orders). Meta restricts general-purpose AI chatbots on the WhatsApp Business platform, so scope will stay narrow, with opt-in and approved templates for outbound messages.

## Roadmap

- [x] Deterministic pricing engine (Decimal math, 5% VAT, price floors, MOQ and stock warnings)
- [x] Discount policy (accept / counter / escalate)
- [x] PII masking and restore
- [x] Rule-based extraction and fuzzy catalog matching
- [x] Draft-quote pipeline with mandatory owner approval
- [x] FastAPI service and Streamlit owner console
- [x] PostgreSQL schema, retention job, tests, CI
- [ ] LLM extractor with strict JSON schema, and an evaluation set of messy real-world messages
- [ ] PostgreSQL persistence and price-sheet upload with verification
- [ ] Live Telegram channel, then WhatsApp Cloud API and email
- [ ] Multi-turn negotiation and clarification loop
- [ ] Follow-up scheduler and delivery/payment status tracking
- [ ] Arabic, Hindi and Urdu understanding
- [ ] Pilot with 3 to 5 Dubai trading businesses and published results
- [ ] Hand-off to an accredited e-invoicing provider

## Limitations

- The prototype uses sample data and an in-memory store; no real customer data is processed.
- Extraction is rule-based until the LLM extractor lands, so very messy messages will trigger clarification questions.
- Single currency (AED) and single tenant in the demo.
- No ERP or accounting integration yet.
- Impact figures in this README are hypotheses until the pilot completes.

## License

MIT. See [LICENSE](LICENSE).
