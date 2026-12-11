import json
from decimal import Decimal
from pathlib import Path

import pytest

from tradepilot.agents.pipeline import approve, handle_inquiry, render_quote_text
from tradepilot.domain.catalog import load_catalog
from tradepilot.domain.models import QuoteStatus

ROOT = Path(__file__).resolve().parents[1]
CATALOG = load_catalog(ROOT / "data/sample/catalog.csv")


def test_end_to_end_quote_with_counter_offer():
    q = handle_inquiry(
        "Hi, need 500 bags cement and 200 pcs 12mm rebar by Thursday. Can you do 12% discount? Call me on +971 50 123 4567",
        CATALOG,
    )
    assert q.status == QuoteStatus.PENDING_APPROVAL
    assert {ln.sku for ln in q.lines} == {"CEM-50", "RBR-12"}
    assert q.discount_requested_pct == Decimal("12")
    assert q.discount_applied_pct == Decimal("8")  # capped by policy
    assert q.vat_amount == (q.subtotal_net * Decimal("0.05")).quantize(Decimal("0.01"))
    assert "+971" not in render_quote_text(q)


def test_unknown_product_triggers_clarification():
    q = handle_inquiry("Looking for 300 gypsum boards", CATALOG)
    assert q.status == QuoteStatus.NEEDS_CLARIFICATION
    assert q.questions


def test_approval_required_and_guarded():
    q = handle_inquiry("100 bags cement", CATALOG)
    assert q.status == QuoteStatus.PENDING_APPROVAL
    approve(q)
    assert q.status == QuoteStatus.APPROVED
    with pytest.raises(ValueError):
        approve(q)


def test_sample_inquiries_do_not_crash():
    for text in json.loads((ROOT / "data/sample/sample_inquiries.json").read_text()):
        handle_inquiry(text, CATALOG)
