# TradePilot (one page)

**What:** web demo where a buyer message becomes an owner-approved quote.
Synthetic data only. Mock LLM, $0 model cost. English + Arabic fully supported;
Hindi/Urdu/Hinglish input recognised, replies EN/AR (native review pending).

**60-second test:** pick the **attack** scenario → it must land in Handoffs as
urgent. Pick **standard** → approve the draft in the queue as trader-a
(password from host). Evidence tab shows the eval table.

**Run locally:**
```bash
pip install -e ".[dev]"
py -m pytest -q            # 85 tests
py evals/run_eval.py        # GATE: PASS, writes evals/reports/<date>.json
py -m streamlit run ui/streamlit_app.py
```

**Deploy (Render, one service):** Blueprint `render.yaml` (Streamlit, `$PORT`,
health `/_stcore/health`, Python 3.12). Set `OWNER_API_KEY`, `APP_SECRET`,
`ADMIN_API_KEY`, `DEMO_A_PASSWORD`, `DEMO_B_PASSWORD` in the dashboard.
Demo logins: trader-a / trader-b. Sandbox code stays in the URL; Reset makes
a new one.

**Measured (2026-12-26, 200 cases):** wrong-quote 0.0, handover recall 0.955,
injection 0, PII 0, leaks 0, clarification 0.969. Targets until measured:
hours saved, conversion, cost/quote at real prices (ESTIMATE).

**Limits:** in-memory store (resets on restart); web channel only; templates
need native-speaker review; rule-based mock over-clarifies (11.9%).
