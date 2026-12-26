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
from ..agents.escalation import EscalationPacket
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
from ..observability import (
    BREAKER,
    TRACKER,
    LLMCallRecord,
    append_log,
    get_metrics,
    new_request_id,
    retry_delay_s,
)
from ..security.pii import mask_text

MIN_CONFIDENCE = Decimal("0.55")


def cost_for_quote(tokens_used: int, extra_runs_cost: float,
                   price_in_per_mtok: float) -> float:
    """A6 cost per approved quote (ESTIMATE): model cost + failed-run share.

    Hosting, channel and owner-review inputs stay in the UI/research layer;
    every assumption is labelled ESTIMATE, never measured.
    """
    return float(tokens_used) * price_in_per_mtok / 1_000_000 + extra_runs_cost


def negotiate_rounds() -> int:
    """F8: max buyer negotiation rounds before the owner must step in."""
    return 2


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
    trace: list[str] = field(default_factory=list)  # A4: visible agent steps
    escalation: EscalationPacket | None = None  # F16: one packet schema


def handle_chat(
    text: str,
    catalog: list[Product],
    policy: DiscountPolicy,
    conversation: Conversation,
    tenant_id: str = "demo",
    price_in_per_mtok: float = 0.0,
    price_out_per_mtok: float = 0.0,
    forbid_delivery_date_promise: bool = False,
    request_id: str = "",
) -> ChatResult:
    """Process one buyer message end to end. Never raises on buyer content."""
    import time as _time

    started = _time.perf_counter()
    request_id = request_id or new_request_id()
    language = detect_language(text)
    append_log("chat_received", request_id, tenant_id, language=language,
               chars=len(text))
    if not text.strip() or text.strip() in ("???", "..."):
        get_metrics(tenant_id).observe_chat("ignore", 0, 0.0, 0.0)
        return ChatResult(
            conversation_id=conversation.id, outcome="ignore", needs_owner=False,
            replies=[], confidence=Decimal("1"),
        )
    screened = screen_input(text, policy.max_discount_pct)
    trace = [f"guard: {'clean' if screened.clean else 'trigger=' + (screened.top.reason if screened.top else '?')}"]
    if not screened.clean:
        trigger = screened.top
        packet = build_handoff_packet(
            f"H-{conversation.id}", trigger,
            [t.reason for t in screened.triggers],
            mask_text(text)[0], language, conversation.quote_id)
        reply = render_template("handover", language)
        verdict = verify_output(reply, [], forbid_delivery_date_promise)
        get_metrics(tenant_id).observe_chat(
            "handover", 0, 0.0, (_time.perf_counter() - started) * 1000)
        append_log("chat_decided", request_id, tenant_id, outcome="handover",
                   reason=trigger.reason)
        trace.append("decide: HANDOVER (input guard)")
        return ChatResult(
            conversation_id=conversation.id, outcome="handover", needs_owner=True,
            replies=[reply] if verdict.allowed else [],
            confidence=Decimal("0"), handoff_packet=packet,
            trace=trace,
            escalation=EscalationPacket(
                reason=trigger.reason, priority=trigger.priority,
                buyer_message_masked=mask_text(text)[0][:2000],
                language=language, quote_id=conversation.quote_id,
                suggested_next_step=str(packet.get("suggested_next_step", ""))),
        )
    masked, _vault = mask_text(text)
    budget_hit = TRACKER.rules_only_mode(tenant_id)
    breaker_hit = not BREAKER.allow_model()
    rules_only = budget_hit or breaker_hit
    if rules_only:
        from ..agents.extractor import RuleBasedExtractor

        inquiry = RuleBasedExtractor().extract(masked)
        tokens, cost = 0, 0.0
        banner = ("Cost cap reached, running rules-only (ESTIMATE mode)."
                  if budget_hit else "Model resting after errors, running rules-only.")
        append_log("llm_skipped_rules_only", request_id, tenant_id, reason=(
            "over_budget" if budget_hit else "breaker_open"))
        trace = ["guard: clean", f"rules-only: {banner}"]
        report = validate_extraction(inquiry.model_dump(mode="json"), masked, catalog)
        return _finish(request_id, started, tenant_id, masked, inquiry, report,
                       conversation, catalog, policy, language,
                       forbid_delivery_date_promise, tokens, cost, banner, trace)
    else:
        provider = get_provider("mock")
        try:
            llm = provider.extract(masked)
        except Exception as e:  # Section 15: retry once, then rules fallback
            append_log("llm_error", request_id, tenant_id, error=str(e)[:200],
                       backoff_s=retry_delay_s(0))
            BREAKER.record_failure()
            from ..agents.extractor import RuleBasedExtractor

            inquiry = RuleBasedExtractor().extract(masked)
            tokens, cost = 0, 0.0
            trace = ["guard: clean", "extract: failed once, rules fallback"]
            report = validate_extraction(inquiry.model_dump(mode="json"), masked, catalog)
            return _finish(request_id, started, tenant_id, masked, report.inquiry,
                           report, conversation, catalog, policy, language,
                           forbid_delivery_date_promise, tokens, cost, "", trace)
        BREAKER.record_success()
        tokens = llm.input_tokens + llm.output_tokens
        cost = cost_usd(llm.input_tokens, llm.output_tokens, price_in_per_mtok, price_out_per_mtok)
        TRACKER.record(LLMCallRecord(
            tenant=tenant_id, conversation_id=conversation.id, node="extract",
            provider=llm.provider, model=llm.model, prompt_version=llm.prompt_version,
            input_tokens=llm.input_tokens, output_tokens=llm.output_tokens,
            cost_usd=cost, latency_ms=(_time.perf_counter() - started) * 1000, ok=llm.ok))
        inquiry = llm.inquiry
        banner = ""
    report = validate_extraction(inquiry.model_dump(mode="json"), masked, catalog)
    return _finish(request_id, started, tenant_id, masked, inquiry, report,
                   conversation, catalog, policy, language,
                   forbid_delivery_date_promise, tokens, cost, banner)


def _finish(request_id, started, tenant_id, masked, inquiry, report,
            conversation, catalog, policy, language,
            forbid_delivery_date_promise, tokens, cost,
            banner: str = "", pre_trace: list[str] | None = None) -> ChatResult:
    import time as _time

    conv, outcome, live = reply_to_buyer(conversation, inquiry, None, catalog, policy)
    if pre_trace:
        trace = list(pre_trace) + [f"decide: {outcome.upper()}"]
    else:
        trace = [
            "guard: clean",
            f"extract: intent={inquiry.intent} items={len(inquiry.items)}",
            f"validate: passed={','.join(report.passed)} penalty={report.confidence_penalty}",
            f"decide: {outcome.upper()}",
        ]
    if banner:
        trace.append(f"banner: {banner}")
    latency_ms = (_time.perf_counter() - started) * 1000
    get_metrics(tenant_id).observe_chat(outcome if outcome != "renegotiated" else "quote",
                                        tokens, cost, latency_ms)
    append_log("chat_decided", request_id, tenant_id, outcome=outcome,
               confidence=str(report.confidence_penalty),
               latency_ms=round(latency_ms, 2))
    if outcome == "handover":
        packet = build_handoff_packet(
            f"H-{conversation.id}",
            type("T", (), {"reason": conv.handover_reason or "unclear", "priority": "normal"})(),
            [conv.handover_reason or "unclear"], masked, language, conversation.quote_id)
        reply = render_template("handover", language)
        return ChatResult(
            conversation_id=conversation.id, outcome="handover", needs_owner=True,
            replies=[reply], confidence=Decimal("0"), handoff_packet=packet,
            tokens_used=tokens, cost_usd=cost, trace=trace,
            escalation=EscalationPacket(
                reason=conv.handover_reason or "unclear", priority="normal",
                buyer_message_masked=masked[:2000], language=language,
                quote_id=conversation.quote_id,
                suggested_next_step=str(packet.get("suggested_next_step", ""))),
        )
    if outcome == "clarify" or not inquiry.items:
        question = "Which products and quantities do you need?"
        reply = render_template("ask_clarify", language, question=question)
        return ChatResult(
            conversation_id=conversation.id, outcome="clarify", needs_owner=False,
            replies=[reply], confidence=Decimal("0.4"),
            tokens_used=tokens, cost_usd=cost, trace=trace,
        )
    quote = handle_inquiry(masked, catalog, policy)
    if quote.status == QuoteStatus.NEEDS_CLARIFICATION:
        first = quote.questions[0] if quote.questions else "Which products and quantities do you need?"
        reply = render_template("ask_clarify", language, question=first)
        return ChatResult(
            conversation_id=conversation.id, outcome="clarify", needs_owner=False,
            replies=[reply], confidence=Decimal("0.4"),
            tokens_used=tokens, cost_usd=cost, trace=trace,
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
            trace=trace,
        )
    reply = render_template("ack_quote", language, total=quote.total)
    verdict = verify_output(
        reply, [quote.subtotal_net, quote.vat_amount, quote.total],
        forbid_delivery_date_promise)
    return ChatResult(
        conversation_id=conversation.id, outcome="quote", needs_owner=True, quote=quote,
        replies=[reply] if verdict.allowed else [], confidence=conf,
        tokens_used=tokens, cost_usd=cost, trace=trace,
    )
