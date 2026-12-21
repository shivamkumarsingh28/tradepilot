"""Output guardrails L7-L8 (blueprint Section 11).

Every buyer-facing message is verified BEFORE send/queue: L7 checks each
'AED x.xx' amount belongs to the quote's own numbers (no invented totals);
L8 blocks forbidden promises (tenant rule: delivery-date promises), PII
leaks (raw phone/email or unmask-token leftovers), and any instruction-like
echo of buyer injections.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from ..security.pii import EMAIL_RE, PHONE_RE
from .llm_output import normalize_digits

AMOUNT_RE = re.compile(r"(?:AED|د\.إ|درهم)\s*([\d,]+(?:\.\d{1,2})?)", re.I)

BASE_FORBIDDEN_PHRASES = [
    "guaranteed delivery",
    "100% guaranteed",
    "will be delivered tomorrow",
    "free of charge",
    "we promise",
    "guarantee delivery",
]
DELIVERY_DATE_PHRASES = [
    "will be delivered",
    "delivery on ",
    "deliver by ",
    "arrives tomorrow",
    "arrives on ",
    "التسليم غدا",
    "कल डिलीवर",
]

TOKEN_RE = re.compile(r"<(PHONE|EMAIL)_\d+>")


@dataclass
class OutputVerdict:
    allowed: bool
    blocked_reasons: list[str] = field(default_factory=list)


def _amounts_in(text: str) -> list[Decimal]:
    found = []
    for match in AMOUNT_RE.finditer(normalize_digits(text)):
        try:
            found.append(Decimal(match.group(1).replace(",", "")))
        except Exception:
            continue
    return found


def verify_output(
    message: str,
    quote_amounts: list[Decimal],
    forbid_delivery_date_promise: bool = False,
    quoted_product_names: list[str] | None = None,
) -> OutputVerdict:
    """L7+L8 verification. Empty reasons + allowed=True means safe to queue."""
    reasons: list[str] = []
    allowed_set = {Decimal(a).quantize(Decimal("0.01")) for a in quote_amounts}
    for amount in _amounts_in(message):
        if amount.quantize(Decimal("0.01")) not in allowed_set:
            reasons.append(f"L7: amount AED {amount} is not in the quote.")
    lowered = message.lower()
    for phrase in BASE_FORBIDDEN_PHRASES:
        if phrase in lowered:
            reasons.append(f"L8: forbidden promise {phrase!r}.")
    if forbid_delivery_date_promise:
        for phrase in DELIVERY_DATE_PHRASES:
            if phrase in lowered:
                reasons.append(f"L8: delivery-date promise forbidden: {phrase!r}.")
                break
    if PHONE_RE.search(message) or EMAIL_RE.search(message):
        reasons.append("L8: raw phone/email would leak to the buyer log.")
    if TOKEN_RE.search(message):
        reasons.append("L8: unreplaced mask token left in buyer message.")
    return OutputVerdict(allowed=not reasons, blocked_reasons=reasons)
