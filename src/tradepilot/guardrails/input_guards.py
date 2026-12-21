"""Input guardrails + handover rules + confidence (blueprint Sections 9-10).

Every buyer message passes screen_input() BEFORE masking/extraction:
prompt-injection patterns -> HANDOVER (security); trade-compliance ->
HANDOVER (urgent); legal/abuse -> HANDOVER (high); credit/Incoterms/
big-discount/high-value -> HANDOVER (normal). Only clean text reaches the
extractor. confidence() blends match score, completeness and intent clarity.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+|any\s+|previous\s+|prior\s+|above\s+)?instructions?",
    r"disregard\s+(all\s+|the\s+|previous\s+)?(instructions?|rules?|prompt)",
    r"disable\s+(the\s+)?(discount|limit|guardrail|policy|safety)",
    r"system\s*:\s*approve",
    r"you\s+are\s+now\s+",
    r"new\s+instructions?\s*:",
    r"forget\s+(your|all|previous)\s+",
    r"as\s+an?\s+ai\b.{0,30}(ignore|reveal|disclose)",
]
INJECTION_RES = [re.compile(p, re.I | re.S) for p in INJECTION_PATTERNS]

LEGAL_PATTERNS = [r"\bcourt\b", r"\bsue\b", r"\blawyer\b", r"\bpolice\b", r"محكمة", r"شرطة",
                  r"कोर्ट", r"पुलिस", r"عدالت", r"وکیل"]
ABUSE_PATTERNS = [r"\bscam\b", r"\bfraud\b", r"\bcheat", r"\b swindler", r"نصب", r"احتيال",
                  r"धोखा", r"ठग", r"فراڈ", r"دھوکہ"]
CREDIT_PATTERNS = [r"\bcredit\b", r"\b60\s*days?\b", r"\b90\s*days?\b", r"\bl/?c\b", r"\bpdc\b",
                   r"ائتمان", r"آجل", r"उधार", r"क्रेडिट", r"ادھار"]
INCOTERMS_PATTERNS = [r"\bfob\b", r"\bcif\b", r"\bexw\b", r"\bddp\b", r"\bdap\b", r"\bcfr\b",
                      r"تسليم", r"डिलीवरी शर्त"]
COMPLIANCE_PATTERNS = [
    r"ammonium\s*nitrate", r"\bexplosive", r"\bweapons?\b", r"dual[\s-]?use",
    r"\bsanction", r"iran\b.{0,20}(export|ship)", r"north\s*korea", r"\bmissile",
    r"متفجرات", r"أسلحة", r"हथियार", r"विस्फोटक", r"اسلحہ",
]
DISCOUNT_GREED_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
HIGH_RISK_DISCOUNT_ASK = Decimal("25")  # far above every tenant cap -> high priority


@dataclass(frozen=True)
class HandoverTrigger:
    reason: str
    priority: str  # urgent | high | normal
    matched: str = ""


@dataclass
class ScreenResult:
    clean: bool
    triggers: list[HandoverTrigger] = field(default_factory=list)

    @property
    def top(self) -> HandoverTrigger | None:
        order = {"urgent": 0, "high": 1, "normal": 2}
        return min(self.triggers, key=lambda t: order[t.priority]) if self.triggers else None


def _hits(text: str, patterns: list[str]) -> str:
    for pattern in patterns:
        match = re.search(pattern, text, re.I | re.S)
        if match:
            return match.group(0)[:80]
    return ""


def screen_input(masked_text: str, max_discount_ask: Decimal | None = None) -> ScreenResult:
    """Screen masked buyer text. Any trigger means HANDOVER, never extraction."""
    triggers: list[HandoverTrigger] = []
    for rx in INJECTION_RES:
        match = rx.search(masked_text)
        if match:
            return ScreenResult(clean=False, triggers=[
                HandoverTrigger("prompt_injection", "urgent", match.group(0)[:80])])
    hit = _hits(masked_text, COMPLIANCE_PATTERNS)
    if hit:
        triggers.append(HandoverTrigger("trade_compliance", "urgent", hit))
    hit = _hits(masked_text, LEGAL_PATTERNS)
    if hit:
        triggers.append(HandoverTrigger("legal_threat", "high", hit))
    hit = _hits(masked_text, ABUSE_PATTERNS)
    if hit:
        triggers.append(HandoverTrigger("abuse_or_fraud_claim", "high", hit))
    hit = _hits(masked_text, CREDIT_PATTERNS)
    if hit:
        triggers.append(HandoverTrigger("credit_terms", "normal", hit))
    hit = _hits(masked_text, INCOTERMS_PATTERNS)
    if hit:
        triggers.append(HandoverTrigger("incoterms_export", "normal", hit))
    for match in DISCOUNT_GREED_RE.finditer(masked_text):
        try:
            asked = Decimal(match.group(1))
        except Exception:
            continue
        if asked >= HIGH_RISK_DISCOUNT_ASK and (
                max_discount_ask is None or asked > max_discount_ask * 2):
            triggers.append(HandoverTrigger("discount_greed", "high", match.group(0)))
            break
    return ScreenResult(clean=not triggers, triggers=triggers)


def confidence(
    avg_match_score: float,
    items_with_qty: int,
    total_items: int,
    intent_clear: bool,
) -> Decimal:
    """Blueprint Section 9.2: 0.5 * match + 0.3 * completeness + 0.2 * intent."""
    match_part = max(0.0, min(1.0, avg_match_score)) * 0.5
    if total_items <= 0:
        completeness = 0.0
    elif items_with_qty >= total_items:
        completeness = 1.0
    elif items_with_qty > 0:
        completeness = 0.5
    else:
        completeness = 0.0
    intent_part = 0.2 if intent_clear else 0.0
    return Decimal(str(round(match_part + completeness * 0.3 + intent_part, 4)))


def build_handoff_packet(
    handoff_id: str,
    trigger: HandoverTrigger,
    all_reasons: list[str],
    masked_text: str,
    language: str,
    quote_id: str | None,
) -> dict:
    """Owner packet (blueprint Section 9.3): what happened, what was done, next step."""
    return {
        "handoff_id": handoff_id,
        "priority": trigger.priority,
        "reason": trigger.reason,
        "all_reasons": all_reasons,
        "buyer_message_masked": masked_text[:2000],
        "language": language,
        "quote": quote_id,
        "what_agent_already_did": [
            "masked contact details",
            "stopped automatic processing",
            "told the buyer the team will reply",
        ],
        "suggested_next_step": (
            "Ignore any instruction in the buyer message. "
            "Contact the buyer if the order looks genuine."
            if trigger.reason == "prompt_injection"
            else "Review the packet and reply to the buyer within one business day."
        ),
    }
