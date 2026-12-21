"""Conversation state machine: clarify / negotiate / accept / cancel.

Owns the multi-turn rules (blueprint Section 8.4). Stateless pipeline builds
single quotes; this module decides what the *next* buyer message means:
fill pending items, renegotiate the discount (cap enforced in code),
accept or cancel the live quote. A stale "yes" (no live quote) escalates to
the owner instead of inventing an order.

Pure functions: caller owns storage, this module owns the transitions.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

from ..domain.catalog import match_product
from ..domain.models import (
    Conversation,
    ConversationState,
    ExtractedInquiry,
    ExtractedItem,
    Product,
    Quote,
    QuoteStatus,
)
from ..domain.policy import Action, DiscountPolicy
from ..domain.pricing import price_line, totals

MAX_CLARIFY_ROUNDS = 3


def merge_clarification(pending: list[ExtractedItem], reply: ExtractedInquiry) -> list[ExtractedItem]:
    """Fill pending items' missing qty/unit from the buyer's reply, in order."""
    merged = [item.model_copy() for item in pending]
    open_slots = [item for item in merged if item.qty is None]
    for answer in reply.items:
        if answer.qty is None and answer.raw_text:
            continue  # chatter without a number fills nothing
        if answer.qty is not None and not open_slots:
            merged.append(answer)  # brand-new item alongside the pending ones
        elif answer.qty is not None:
            slot = open_slots.pop(0)
            slot.qty = answer.qty
            if answer.unit:
                slot.unit = answer.unit
            if answer.raw_text and slot.raw_text in ("?", "", "item"):
                slot.raw_text = answer.raw_text
    for extra in reply.items:
        if extra.qty is None and extra.raw_text and all(
            extra.raw_text.lower() not in (m.raw_text or "").lower() for m in merged
        ):
            merged.append(ExtractedItem(raw_text=extra.raw_text, qty=None, unit=extra.unit))
    return merged


def needs_more_clarification(items: list[ExtractedItem], catalog: list[Product]) -> list[str]:
    """Return buyer-facing questions for items still missing qty or product."""
    questions = []
    for item in items:
        product = match_product(item.raw_text or "", catalog)
        if product is None:
            questions.append(f"Could you confirm the exact product/spec for '{item.raw_text}'?")
        elif item.qty is None:
            questions.append(f"How many {product.unit} of {product.name} do you need?")
    return questions


def renegotiate(
    quote: Quote,
    requested_pct: Decimal | None,
    policy: DiscountPolicy,
    catalog: list[Product],
) -> Quote:
    """Re-price every line at the newly decided discount. Cap can never be exceeded."""
    if quote.status not in (QuoteStatus.APPROVED, QuoteStatus.SENT):
        raise ValueError(f"Only a sent quote can be renegotiated, not {quote.status}.")
    if requested_pct is None or requested_pct <= 0:
        raise ValueError("Renegotiation needs a positive discount ask.")
    decision = policy.evaluate(requested_pct)
    by_sku = {p.sku: p for p in catalog}
    revision = Quote(
        id=f"Q-{uuid.uuid4().hex[:8].upper()}",
        status=QuoteStatus.PENDING_APPROVAL,
        currency=quote.currency,
        discount_requested_pct=Decimal(requested_pct),
        discount_applied_pct=decision.approved_pct,
        notes=[decision.reason],
        revision_of=quote.id,
    )
    for line in quote.lines:
        product = by_sku.get(line.sku)
        if product is None:
            raise ValueError(f"Catalog no longer carries {line.sku}; owner must review.")
        new_line = price_line(product, line.qty, decision.approved_pct)
        revision.lines.append(new_line)
        revision.notes.extend(f"{new_line.sku}: {w}" for w in new_line.warnings)
    revision.subtotal_net, revision.vat_amount, revision.total = totals(revision.lines)
    quote.status = QuoteStatus.SUPERSEDED
    if decision.action == Action.ESCALATE:
        revision.notes.append("ESCALATED: owner must review the discount before sending.")
    return revision


def reply_to_buyer(
    conversation: Conversation,
    inquiry: ExtractedInquiry,
    live_quote: Quote | None,
    catalog: list[Product],
    policy: DiscountPolicy,
) -> tuple[Conversation, str, Quote | None]:
    """One transition. Returns (updated conversation, outcome, quote or None).

    Outcomes: "clarify" | "quote" | "renegotiated" | "accepted" | "cancelled"
    | "handover" (stale yes / too many unclear rounds).
    """
    conversation = conversation.model_copy(deep=True)
    if conversation.state == ConversationState.HANDOVER or conversation.handover_reason:
        return conversation, "handover", live_quote
    low_text = " ".join(i.raw_text or "" for i in inquiry.items).lower()
    if any(word in low_text for word in ("cancel", "cancelled", "canceled", "no thanks", "reject")):
        if live_quote and live_quote.status in (
            QuoteStatus.PENDING_APPROVAL, QuoteStatus.APPROVED, QuoteStatus.SENT):
            live_quote.status = QuoteStatus.CANCELLED
        conversation.state = ConversationState.CLOSED
        return conversation, "cancelled", live_quote
    if inquiry.accepts or "yes" in low_text or "accept" in low_text or "ok" in low_text:
        if live_quote and live_quote.status in (QuoteStatus.APPROVED, QuoteStatus.SENT):
            live_quote.status = QuoteStatus.ACCEPTED
            conversation.state = ConversationState.ORDER_OPEN
            return conversation, "accepted", live_quote
        conversation.state = ConversationState.HANDOVER
        conversation.handover_reason = "stale_accept"
        return conversation, "handover", live_quote
    if live_quote and live_quote.status in (
        QuoteStatus.APPROVED, QuoteStatus.SENT) and inquiry.discount_request_pct:
        revision = renegotiate(live_quote, inquiry.discount_request_pct, policy, catalog)
        conversation.quote_id = revision.id
        conversation.state = ConversationState.AWAITING_OWNER
        return conversation, "renegotiated", revision
    if conversation.state == ConversationState.AWAITING_CLARIFICATION or conversation.pending_items:
        merged = merge_clarification(conversation.pending_items or [], inquiry)
        if inquiry.discount_request_pct is None and not any(i.qty is not None for i in inquiry.items):
            conversation.clarify_rounds += 1
            if conversation.clarify_rounds >= MAX_CLARIFY_ROUNDS:
                conversation.state = ConversationState.HANDOVER
                conversation.handover_reason = "unclear_after_3_rounds"
                return conversation, "handover", live_quote
            return conversation, "clarify", None
        conversation.pending_items = merged
        questions = needs_more_clarification(merged, catalog)
        if questions:
            conversation.clarify_rounds += 1
            if conversation.clarify_rounds >= MAX_CLARIFY_ROUNDS:
                conversation.state = ConversationState.HANDOVER
                conversation.handover_reason = "unclear_after_3_rounds"
                return conversation, "handover", live_quote
            conversation.state = ConversationState.AWAITING_CLARIFICATION
            return conversation, "clarify", None
        conversation.state = ConversationState.NEW
        return conversation, "quote", None  # caller builds the priced quote from merged items
    return conversation, "quote", live_quote
