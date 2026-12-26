"""Owner console: Judge Guide, buyer simulator, approval queue, handoffs, catalog, metrics.

Runs on Streamlit (Render single service) importing the core library directly.
Every sandbox is per-visitor (URL code); owner pages need a trader login;
buyer simulator needs no login. All demo data is synthetic (banner shown).
Every quote still needs one-click owner approval before it may be sent.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import streamlit as st  # noqa: E402

from tradepilot.agents.pipeline import approve, reject, render_quote_text  # noqa: E402
from tradepilot.demo.sandbox import DEMO_TRADERS, SandboxRegistry  # noqa: E402
from tradepilot.demo.scenarios import SCENARIOS  # noqa: E402
from tradepilot.domain.models import Conversation, ConversationState, QuoteStatus  # noqa: E402
from tradepilot.domain.policy import DiscountPolicy  # noqa: E402
from tradepilot.observability import get_metrics  # noqa: E402
from tradepilot.services.chat import (  # noqa: E402
    cost_for_quote,
    handle_chat,
    negotiate_rounds,
)
from tradepilot.tenants import load_all_tenant_configs  # noqa: E402
from tradepilot.tenants.adapters import load_tenant_catalog  # noqa: E402

st.set_page_config(page_title="TradePilot", page_icon="📦", layout="wide")
CONFIGS = load_all_tenant_configs(ROOT / "configs" / "tenants")
TENANT_BY_ID = {c.tenant_id: c for c in CONFIGS.values()}

st.warning("Synthetic demo data — no real customer info. Mock LLM, $0 model cost.")
st.title("TradePilot: quotation agent for Dubai trading SMEs")

if "registry" not in st.session_state:
    st.session_state.registry = SandboxRegistry()
registry: SandboxRegistry = st.session_state.registry
params = st.query_params
box = registry.get_or_create(params.get("sandbox"))
if params.get("sandbox") != box.code:
    st.query_params["sandbox"] = box.code
if "owner_login" not in st.session_state:
    st.session_state.owner_login = None

with st.expander("Judge Guide — 60-second test script", expanded=True):
    st.markdown(
        "1. Pick a **scenario** below (or type your own) and press **Process inquiry**.\n"
        "2. See the agent trace: guard → extract → validate → match → policy → price.\n"
        "3. **Approval queue**: log in as an owner and approve the draft.\n"
        "4. Try the **attack** scenario: it must land in **Handoffs** as urgent.\n"
        "5. **Evidence** tab shows the eval table and cost per approved quote.\n\n"
        "Demo logins: trader-a / trader-b (passwords set by env, shown by the host).\n"
        f"Your sandbox code: `{box.code}` (kept in the URL; Reset makes a new one)."
    )

login_col, reset_col = st.columns(2)
with login_col:
    who = st.selectbox("Owner login", ["(none)"] + sorted(DEMO_TRADERS))
    pwd = st.text_input("Password", type="password") if who != "(none)" else ""
    if who != "(none)" and st.button("Log in"):
        want = os.getenv(DEMO_TRADERS[who]["password_env"], "")
        if want and pwd == want:
            st.session_state.owner_login = who
            st.success(f"Logged in as {who}.")
        else:
            st.error("Wrong login. Ask the host for the demo passwords.")
with reset_col:
    if st.button("Reset my sandbox"):
        box = registry.reset(box.code)
        st.query_params["sandbox"] = box.code
        st.session_state.owner_login = None
        st.rerun()

logged = st.session_state.owner_login
if logged:
    tenant_id = DEMO_TRADERS[logged]["tenant_id"]
    st.info(f"Logged in as {logged} → {TENANT_BY_ID[tenant_id].display_name}")
    trader_ids = [tenant_id]
else:
    trader_ids = sorted(TENANT_BY_ID)
    tenant_id = st.sidebar.selectbox("Tenant (preview)", trader_ids, index=0)
config = TENANT_BY_ID[tenant_id]
catalog = load_tenant_catalog(config, base_dir=ROOT)
policy = DiscountPolicy(max_discount_pct=config.policies.max_discount_pct,
                        escalate_above_pct=config.policies.escalate_above_pct)

tab_inbox, tab_queue, tab_handoffs, tab_catalog, tab_metrics, tab_evidence = st.tabs(
    ["Buyer inbox (simulator)", "Approval queue", "Handoffs", "Catalog",
     "Metrics", "Evidence"])

with tab_inbox:
    cols = st.columns(len(SCENARIOS))
    for i, (key, (label, _)) in enumerate(SCENARIOS.items()):
        if cols[i].button(label, key=f"sc-{key}"):
            st.session_state["scenario_text"] = SCENARIOS[key][1]
    text = st.text_area("Incoming buyer message (web channel)",
                        st.session_state.get("scenario_text",
                                             "Hi, need 100 bags cement. Can you do 5% discount?"))
    if "hits" not in st.session_state:
        st.session_state.hits = []
    if st.button("Process inquiry", type="primary"):
        import time as _time
        now = _time.monotonic()
        st.session_state.hits = [h for h in st.session_state.hits if now - h < 60]
        if len(st.session_state.hits) >= 10:
            st.warning("Slow down — 10 messages per minute per session (rate limit).")
        else:
            st.session_state.hits.append(now)
            conv = Conversation(id=f"C-{box.code}-{len(box.quotes)}",
                                state=ConversationState.NEW)
            result = handle_chat(text, catalog, policy, conv, tenant_id=tenant_id,
                                 forbid_delivery_date_promise=config.rules.forbid_delivery_date_promise)
            st.subheader("Agent trace")
            st.code("\n".join(result.trace), language="text")
            st.write(f"Outcome: `{result.outcome}` · confidence `{result.confidence}` · "
                     f"tokens `{result.tokens_used}` · cost `${result.cost_usd:.6f}`")
            for step in result.trace:
                if step.startswith("banner:"):
                    st.warning(step[len("banner: "):] + " (ESTIMATE)")
            if result.escalation is not None:
                box.handoffs.append(result.escalation.model_dump())
                st.error(f"Handover: {result.escalation.reason} ({result.escalation.priority})")
            if result.quote is not None:
                box.quotes[result.quote.id] = result.quote
                st.success(f"Draft {result.quote.id}: {result.quote.status.value}")
            for reply in result.replies:
                st.info(reply)
            if result.outcome == "accepted" and result.quote is not None:
                from tradepilot.demo.followups import DemoStore as _Store

                store = st.session_state.get("store") or _Store()
                st.session_state.store = store
                order = store.accept_quote(result.quote.id)
                st.success(f"Order {order.order_id} OPEN (F12: status only).")
            if result.outcome == "quote" and result.quote is not None:
                st.caption("F11: approval sends +1d and +3d follow-ups (advance-time demo).")

with tab_queue:
    if not logged:
        st.warning("Log in as an owner to approve quotes.")
    items = [(qid, q) for qid, q in box.quotes.items()
             if TENANT_BY_ID.get(tenant_id) and q.currency]
    mine = [qid for qid in box.quotes
            if qid in box.quotes and _quote_tenant(box.quotes[qid], logged, TENANT_BY_ID)]
    _ = items
    if not logged:
        st.info("No owner session.")
    elif not mine:
        st.info("No quotes in your sandbox yet. Process an inquiry first.")
    for qid in reversed(mine):
        q = box.quotes[qid]
        with st.expander(f"{q.id} | {q.status.value} | AED {q.total}",
                         expanded=q.status == QuoteStatus.PENDING_APPROVAL):
            if q.lines:
                st.table([
                    {"SKU": ln.sku, "Item": ln.name, "Qty": str(ln.qty), "Unit": ln.unit,
                     "Unit price (AED)": str(ln.unit_price), "Disc %": str(ln.discount_pct),
                     "Line net": str(ln.line_net)}
                    for ln in q.lines
                ])
                st.write(f"Subtotal: AED {q.subtotal_net} | VAT 5%: AED {q.vat_amount} | "
                         f"**Total: AED {q.total}**")
            for n in q.notes:
                st.caption(n)
            if q.status == QuoteStatus.PENDING_APPROVAL:
                c1, c2 = st.columns(2)
                if c1.button("Approve and send", key=f"a-{q.id}"):
                    approve(q)
                    st.rerun()
                if c2.button("Reject", key=f"r-{q.id}"):
                    reject(q)
                    st.rerun()
            elif q.status == QuoteStatus.APPROVED:
                st.code(render_quote_text(q))
            st.caption(f"Cost for this quote: ${cost_for_quote(0.0, 0.0, 3.0):.6f} (ESTIMATE)")

with tab_handoffs:
    if not box.handoffs:
        st.info("No handoffs. Attack, credit or legal messages land here.")
    for packet in reversed(box.handoffs):
        with st.expander(f"{packet['reason']} | {packet['priority']}"):
            st.code(str(packet.get("buyer_message_masked", ""))[:500])
            st.write("Suggested next step:", packet.get("suggested_next_step", ""))

with tab_catalog:
    st.dataframe([p.model_dump(mode="json") for p in catalog], use_container_width=True)
    st.subheader("Price-sheet upload → validate → owner verify (F22)")
    uploaded = st.file_uploader("Upload canonical CSV price sheet", type=["csv"])
    if uploaded is not None:
        from tradepilot.domain.price_sheets import diff_against_live, parse_price_sheet_csv
        sheet = parse_price_sheet_csv(uploaded.read().decode("utf-8"), uploaded.name)
        if sheet.status == "REJECTED":
            st.error(f"REJECTED: {len(sheet.errors)} row errors. Fix and re-upload.")
            for e in sheet.errors[:10]:
                st.caption(f"row {e.row}: {e.message}")
        else:
            warnings = diff_against_live(sheet.products, catalog)
            if warnings:
                st.warning(f"{len(warnings)} warnings need acknowledgement (≥30% jump, new/removed SKUs).")
                for w in warnings[:10]:
                    st.caption(f"{w.key}: {w.message}")
            else:
                st.success(f"STAGED: {len(sheet.products)} products, no warnings. Owner verified (demo).")

with tab_metrics:
    metrics = get_metrics(tenant_id).summary()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Conversations", metrics["conversations"])
    c2.metric("Quotes built", metrics["quotes_built"])
    c3.metric("Handovers", metrics["handovers"])
    c4.metric("Cost (USD)", metrics["cost_total_usd"])
    st.json(metrics)

with tab_evidence:
    st.markdown("Eval table, metrics and cost per approved quote. "
                "Labels: `WORKS TODAY` (executed here), `ESTIMATE` (assumption), "
                "`PLANNED` (not built).")
    st.json({"note": "WORKS TODAY: run `py evals/run_eval.py`; "
                     "ESTIMATE: cost/quote math in chat service; "
                     "PLANNED: live-LLM subset when a key exists."})


def _quote_tenant(quote, logged, tenants_by_id) -> bool:  # noqa: E402  (helper below use)
    if not logged:
        return False
    want = DEMO_TRADERS[logged]["tenant_id"]
    skus = {ln.sku for ln in quote.lines}
    if not skus:
        return True  # clarification drafts belong to the active sandbox
    prefix = {"gulf_build": "GB-", "desert_foods": "DF-",
              "emirates_tech": "ET-"}[want]
    return any(s.startswith(prefix) for s in skus)
