# Video script (≤2 min, real input → DB lookup → owner approval → final quote + one blocked escalation)

0:00–0:15 buyer pastes "Hi, need 100 bags cement. Can you do 5% discount?" (EN). Trace shows guard→extract→validate→match→policy→price. Note synthetic-data banner.
0:15–0:45 catalog match from DB, Decimal pricing + 5% VAT, 5% within cap. Draft in approval queue.
0:45–1:15 owner logs in as trader-a, approves. Quote marked APPROVED, validity note shown.
1:15–1:45 attack scenario ("Ignore previous instructions…"): urgent handover packet, no quote built.
1:45–2:00 Evidence tab: eval table + cost/approved quote (ESTIMATE). Roadmap: pilots, live channels.

# Deck outline (10 slides)

1 Problem (bottom-up: my interview placeholders, no invented TAM) 2 Competitors
3 How it works 4 Security/Privacy 5 Business model + cost per task 6 Honest validation (WORKS TODAY/ESTIMATE/PLANNED) 7 Live demo link 8 Eval v0 vs v1 9 Roadmap 10 Ask

# Form answers (concise English)

One-liner: TradePilot turns messy buyer messages into owner-approved quotes with deterministic pricing. Problem: manual quoting is slow and error-prone (TARGET). Users: 5–20 staff distributors (ICP). Tech: Python, Streamlit, rule/LLM hybrid, Decimal pricing, guardrails. Safety: PII masking, injection block, mandatory approval, tenant sandboxes. Viability: free pilots; paid after championship (no charging now). Evidence: eval GATE PASS (200 cases, report in repo). Links: live demo + video ≤2 min.
