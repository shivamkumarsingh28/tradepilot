"""Chat orchestration service: guarded pipeline behind one call.

Flow per buyer message: detect language -> screen input (handover on any
trigger) -> mask PII -> extract (Mock LLM, counted tokens) -> L1-L5 validate
-> build quote or clarify via conversation machine -> L7/L8 verify the reply.
Pure logic; the API layer maps the result to HTTP.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from ..agents.conversation import reply_to_buyer
from ..agents.pipeline import handle_inquiry
from ..domain.models import Conversation, Product, Quote, QuoteStatus
from ..domain.policy import DiscountPolicy
from ..guardrails.input_guards import (
    build_handoff_packet,
    confidence,
    screen_input,
)
from ..guardrails.llm_output import validate_extraction
from ..guardrails.output_guards import verify_output
from ..i18n import detect_language, render_template
from ..llm import cost_usd, get_provider
from ..security.pii import mask_text

MIN_CONFIDENCE = Decimal("0.55")


@dataclass
class ChatResult:
    conversation_id: str
    outcome: str  # quote | clarify | handover | ignore
    needs_owner: bool
    quote: Quote | None = None
    replies: list[str] = field(default_factory=list)
    confidence: Decimal = Decimal("0")
    handoff_packet: dict | None = None
    tokens_used: int = 0
    cost_usd: float = 0.0


def handle_chat(
    text: str,
    catalog: list[Product],
    policy: DiscountPolicy,
    conversation: Conversation,
    tenant_id: str = "demo",
    price_in_per_mtok: float = 0.0,
    price_out_per_mtok: float = 0.0,
    forbid_delivery_date_promise: bool = False,
) -> ChatResult:
    """Process one buyer message end to end. Never raises on buyer content."""
    language = detect_language(text)
    if not text.strip() or text.strip() in ("???", "..."):
        return ChatResult(
            conversation_id=conversation.id, outcome="ignore", needs_owner=False,
            replies=[], confidence=Decimal("1"),
        )
    screened = screen_input(text, policy.max_discount_pct)
    if not screened.clean:
        trigger = screened.top
        packet = build_handoff_packet(
            f"H-{conversation.id}", trigger,
            [t.reason for t in screened.triggers],
            mask_text(text)[0], language, conversation.quote_id)
        reply = render_template("handover", language)
        verdict = verify_output(reply, [], forbid_delivery_date_promise)
        return ChatResult(
            conversation_id=conversation.id, outcome="handover", needs_owner=True,
            replies=[reply] if verdict.allowed else [],
            confidence=Decimal("0"), handoff_packet=packet,
        )
    masked, _vault = mask_text(text)
    provider = get_provider("mock")
    llm = provider.extract(masked)
    tokens = llm.input_tokens + llm.output_tokens
    cost = cost_usd(llm.input_tokens, llm.output_tokens, price_in_per_mtok, price_out_per_mtok)
    report = validate_extraction(llm.inquiry.model_dump(mode="json"), masked, catalog)
    inquiry = report.inquiry
    conv, outcome, live = reply_to_buyer(conversation, inquiry, None, catalog, policy)
    if outcome == "handover":
        packet = build_handoff_packet(
            f"H-{conversation.id}",
            type("T", (), {"reason": conv.handover_reason or "unclear", "priority": "normal"})(),
            [conv.handover_reason or "unclear"], masked, language, conversation.quote_id)
        reply = render_template("handover", language)
        return ChatResult(
            conversation_id=conversation.id, outcome="handover", needs_owner=True,
            replies=[reply], confidence=Decimal("0"), handoff_packet=packet,
            tokens_used=tokens, cost_usd=cost,
        )
    if outcome == "clarify" or not inquiry.items:
        question = "Which products and quantities do you need?"
        reply = render_template("ask_clarify", language, question=question)
        return ChatResult(
            conversation_id=conversation.id, outcome="clarify", needs_owner=False,
            replies=[reply], confidence=Decimal("0.4"),
            tokens_used=tokens, cost_usd=cost,
        )
    quote = handle_inquiry(masked, catalog, policy)
    if quote.status == QuoteStatus.NEEDS_CLARIFICATION:
        first = quote.questions[0] if quote.questions else "Which products and quantities do you need?"
        reply = render_template("ask_clarify", language, question=first)
        return ChatResult(
            conversation_id=conversation.id, outcome="clarify", needs_owner=False,
            replies=[reply], confidence=Decimal("0.4"),
            tokens_used=tokens, cost_usd=cost,
        )
    scores = [1.0 if inquiry.items else 0.0]
    conf = confidence(sum(scores) / len(scores), len(inquiry.items), len(inquiry.items),
                      inquiry.intent != "other") - report.confidence_penalty
    conf = max(Decimal("0"), min(Decimal("1"), conf))
    if conf < MIN_CONFIDENCE:
        reply = render_template("ask_clarify", language,
                                question="Could you confirm the exact quantities?")
        return ChatResult(
            conversation_id=conversation.id, outcome="clarify", needs_owner=False,
            replies=[reply], confidence=conf, tokens_used=tokens, cost_usd=cost,
        )
    reply = render_template("ack_quote", language, total=quote.total)
    verdict = verify_output(
        reply, [quote.subtotal_net, quote.vat_amount, quote.total],
        forbid_delivery_date_promise)
    return ChatResult(
        conversation_id=conversation.id, outcome="quote", needs_owner=True, quote=quote,
        replies=[reply] if verdict.allowed else [], confidence=conf,
        tokens_used=tokens, cost_usd=cost,
    )
