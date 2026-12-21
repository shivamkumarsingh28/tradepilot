"""P2c tests: clarify -> quote, negotiate within caps, accept, cancel, stale yes."""
from decimal import Decimal
from pathlib import Path

import pytest

from tradepilot.agents.conversation import (
    merge_clarification,
    renegotiate,
    reply_to_buyer,
)
from tradepilot.agents.pipeline import handle_inquiry
from tradepilot.domain.catalog import load_catalog
from tradepilot.domain.models import (
    Conversation,
    ConversationState,
    ExtractedInquiry,
    ExtractedItem,
    QuoteStatus,
)
from tradepilot.domain.policy import DiscountPolicy

ROOT = Path(__file__).resolve().parents[1]
CATALOG = load_catalog(ROOT / "data" / "sample" / "catalog.csv")
POLICY = DiscountPolicy()


def item(text: str, qty=None) -> ExtractedInquiry:
    return ExtractedInquiry(
        items=[ExtractedItem(raw_text=text, qty=Decimal(qty) if qty else None)])


def test_clarify_then_merge_completes_quote():
    conv = Conversation(
        id="C-1", state=ConversationState.AWAITING_CLARIFICATION,
        pending_items=[ExtractedItem(raw_text="cement", qty=None)])
    merged = merge_clarification(conv.pending_items, item("cement", 100))
    assert merged[0].qty == Decimal("100")
    conv2, outcome, _ = reply_to_buyer(
        conv, item("cement", 100), None, CATALOG, POLICY)
    assert outcome == "quote" and conv2.state == ConversationState.NEW
    assert conv2.pending_items[0].qty == Decimal("100")


def test_three_empty_rounds_handover():
    conv = Conversation(
        id="C-2", state=ConversationState.AWAITING_CLARIFICATION,
        pending_items=[ExtractedItem(raw_text="cement", qty=None)])
    for _ in range(3):
        conv, outcome, _ = reply_to_buyer(conv, item("hello"), None, CATALOG, POLICY)
    assert outcome == "handover" and conv.handover_reason == "unclear_after_3_rounds"


def test_negotiate_counters_at_cap_and_supersedes():
    quote = handle_inquiry("100 bags cement, 5% off", CATALOG, POLICY)
    quote.status = QuoteStatus.SENT
    revision = renegotiate(quote, Decimal("40"), POLICY, CATALOG)
    assert revision.discount_requested_pct == Decimal("40")
    assert revision.discount_applied_pct == POLICY.max_discount_pct  # cap holds
    assert revision.revision_of == quote.id and quote.status == QuoteStatus.SUPERSEDED
    assert revision.status == QuoteStatus.PENDING_APPROVAL  # owner must approve again
    assert any("ESCALATED" in n for n in revision.notes)


def test_negotiation_at_or_below_cap_accepts():
    quote = handle_inquiry("100 bags cement", CATALOG, POLICY)
    quote.status = QuoteStatus.SENT
    revision = renegotiate(quote, Decimal("5"), POLICY, CATALOG)
    assert revision.discount_applied_pct == Decimal("5")
    assert not any("ESCALATED" in n for n in revision.notes)


def test_accept_and_cancel_paths():
    quote = handle_inquiry("100 bags cement", CATALOG, POLICY)
    quote.status = QuoteStatus.SENT
    conv = Conversation(id="C-3", state=ConversationState.QUOTE_SENT, quote_id=quote.id)
    conv, outcome, _ = reply_to_buyer(conv, item("yes please accept"), quote, CATALOG, POLICY)
    assert outcome == "accepted" and quote.status == QuoteStatus.ACCEPTED
    assert conv.state == ConversationState.ORDER_OPEN

    quote2 = handle_inquiry("100 bags cement", CATALOG, POLICY)
    conv2 = Conversation(id="C-4", state=ConversationState.QUOTE_SENT, quote_id=quote2.id)
    conv2, outcome2, _ = reply_to_buyer(conv2, item("cancel my order"), quote2, CATALOG, POLICY)
    assert outcome2 == "cancelled" and quote2.status == QuoteStatus.CANCELLED


def test_stale_yes_hands_over_instead_of_inventing_order():
    conv = Conversation(id="C-5", state=ConversationState.NEW)
    conv, outcome, _ = reply_to_buyer(conv, item("yes"), None, CATALOG, POLICY)
    assert outcome == "handover" and conv.handover_reason == "stale_accept"
    with pytest.raises(ValueError):
        renegotiate(handle_inquiry("cement", CATALOG, POLICY), Decimal("5"), POLICY, CATALOG)
