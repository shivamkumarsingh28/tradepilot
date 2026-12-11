"""Owner console (demo mode): simulate a buyer inquiry, review the draft quote, approve in one click.

Runs standalone on Streamlit Community Cloud by importing the core library directly.
In the full deployment it talks to the FastAPI service instead.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import streamlit as st  # noqa: E402

from tradepilot.agents.pipeline import approve, handle_inquiry, reject, render_quote_text  # noqa: E402
from tradepilot.domain.catalog import load_catalog  # noqa: E402
from tradepilot.domain.models import QuoteStatus  # noqa: E402
from tradepilot.domain.policy import DiscountPolicy  # noqa: E402

st.set_page_config(page_title="TradePilot", page_icon="📦", layout="wide")

if "quotes" not in st.session_state:
    st.session_state.quotes = {}
catalog = load_catalog(ROOT / "data/sample/catalog.csv")

st.title("TradePilot: quotation agent for Dubai trading SMEs")
st.caption("Demo mode. Prices are sample data. Every quote needs owner approval before it is sent.")

tab_inbox, tab_queue, tab_catalog = st.tabs(["Buyer inbox (simulator)", "Approval queue", "Catalog"])

with tab_inbox:
    default = "Hi, need 500 bags cement and 200 pcs 12mm rebar by Thursday. Can you do 12% discount? Call me on +971 50 123 4567"
    text = st.text_area("Incoming buyer message (WhatsApp / Telegram / email)", default, height=120)
    max_disc = st.slider("Owner's discount limit (%)", 0, 20, 8)
    if st.button("Process inquiry", type="primary"):
        q = handle_inquiry(text, catalog, DiscountPolicy(max_discount_pct=max_disc))
        st.session_state.quotes[q.id] = q
        st.success(f"Draft {q.id} created: {q.status.value}")
        if q.questions:
            st.warning("Clarifying questions for the buyer:\n\n" + "\n".join(f"- {x}" for x in q.questions))

with tab_queue:
    pending = [q for q in st.session_state.quotes.values()]
    if not pending:
        st.info("No quotes yet. Process an inquiry first.")
    for q in reversed(pending):
        with st.expander(f"{q.id} | {q.status.value} | AED {q.total}", expanded=q.status == QuoteStatus.PENDING_APPROVAL):
            if q.lines:
                st.table([
                    {"SKU": ln.sku, "Item": ln.name, "Qty": str(ln.qty), "Unit": ln.unit,
                     "Unit price (AED)": str(ln.unit_price), "Disc %": str(ln.discount_pct), "Line net": str(ln.line_net)}
                    for ln in q.lines
                ])
                st.write(f"Subtotal: AED {q.subtotal_net}  |  VAT 5%: AED {q.vat_amount}  |  **Total: AED {q.total}**")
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

with tab_catalog:
    st.dataframe([p.model_dump(mode="json") for p in catalog], use_container_width=True)
