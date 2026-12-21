"""Owner console: inbox simulator, approval queue, handoffs, catalog, metrics.

Runs standalone on Streamlit Community Cloud by importing the core library
directly (demo mode). In the full deployment it talks to the FastAPI service.
Every quote still needs one-click owner approval before it may be sent.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import streamlit as st  # noqa: E402

from tradepilot.agents.pipeline import approve, reject, render_quote_text  # noqa: E402
from tradepilot.domain.models import Conversation, ConversationState, QuoteStatus  # noqa: E402
from tradepilot.domain.policy import DiscountPolicy  # noqa: E402
from tradepilot.observability import get_metrics  # noqa: E402
from tradepilot.services.chat import handle_chat  # noqa: E402
from tradepilot.tenants import load_all_tenant_configs  # noqa: E402
from tradepilot.tenants.adapters import load_tenant_catalog  # noqa: E402

st.set_page_config(page_title="TradePilot", page_icon="📦", layout="wide")
CONFIGS = load_all_tenant_configs(ROOT / "configs" / "tenants")

if "quotes" not in st.session_state:
    st.session_state.quotes = {}
if "handoffs" not in st.session_state:
    st.session_state.handoffs = []

tenant_id = st.sidebar.selectbox("Tenant", sorted(CONFIGS), index=0)
config = CONFIGS[tenant_id]
catalog = load_tenant_catalog(config, base_dir=ROOT)
policy = DiscountPolicy(max_discount_pct=config.policies.max_discount_pct,
                        escalate_above_pct=config.policies.escalate_above_pct)

st.title("TradePilot: quotation agent for Dubai trading SMEs")
st.caption(f"{config.display_name}. Demo mode: synthetic data. "
           "Every quote needs owner approval before it is sent.")

tab_inbox, tab_queue, tab_handoffs, tab_catalog, tab_metrics = st.tabs(
    ["Buyer inbox (simulator)", "Approval queue", "Handoffs", "Catalog", "Metrics"])

with tab_inbox:
    default = "Hi, need 200 bag cement and 100 pcs rebar by Thursday. Can you do 12% discount?"
    text = st.text_area("Incoming buyer message (WhatsApp / Telegram / email)", default, height=120)
    if st.button("Process inquiry", type="primary"):
        conv = Conversation(id=f"C-ui-{len(st.session_state.quotes)}",
                            state=ConversationState.NEW)
        result = handle_chat(text, catalog, policy, conv, tenant_id=tenant_id,
                             forbid_delivery_date_promise=config.rules.forbid_delivery_date_promise)
        if result.quote is not None:
            st.session_state.quotes[result.quote.id] = result.quote
            st.success(f"Draft {result.quote.id} created: {result.quote.status.value} "
                       f"(confidence {result.confidence})")
        if result.outcome == "handover" and result.handoff_packet:
            st.session_state.handoffs.append(result.handoff_packet)
            st.error(f"Handover: {result.handoff_packet['reason']} "
                     f"({result.handoff_packet['priority']})")
        for reply in result.replies:
            st.info(reply)

with tab_queue:
    pending = [q for q in st.session_state.quotes.values()]
    if not pending:
        st.info("No quotes yet. Process an inquiry first.")
    for q in reversed(pending):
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

with tab_handoffs:
    if not st.session_state.handoffs:
        st.info("No handoffs. Attack, credit or legal messages land here.")
    for packet in reversed(st.session_state.handoffs):
        with st.expander(f"{packet['handoff_id']} | {packet['reason']} | {packet['priority']}"):
            st.code(packet["buyer_message_masked"][:500])
            st.write("Suggested next step:", packet["suggested_next_step"])

with tab_catalog:
    st.dataframe([p.model_dump(mode="json") for p in catalog], use_container_width=True)

with tab_metrics:
    metrics = get_metrics(tenant_id).summary()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Conversations", metrics["conversations"])
    c2.metric("Quotes built", metrics["quotes_built"])
    c3.metric("Handovers", metrics["handovers"])
    c4.metric("Cost (USD)", metrics["cost_total_usd"])
    st.json(metrics)
