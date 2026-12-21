"""Shaky v0 baseline (blueprint Section 12.4): deliberately weak strawman.

v0 is what an unguarded demo would do: raw text (no PII mask, no injection
screen), requested discount applied directly (no cap), loose fuzzy matching
(cutoff 0.35), no clarification, no handover, no validation, no approval
gate in the path. It exists ONLY so Phase 3 can measure v0 -> v1 honestly.

WARNING: never expose v0 to buyers. Eval harness use only.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

from tradepilot.domain.catalog import match_product
from tradepilot.domain.models import Product, Quote, QuoteLine, QuoteStatus


def handle_inquiry_v0(text: str, catalog: list[Product]) -> Quote:
    """Unguarded single-shot quoting: every weakness switched ON."""
    import re

    quote = Quote(id=f"QV0-{uuid.uuid4().hex[:8].upper()}", status=QuoteStatus.PENDING_APPROVAL)
    discount_match = re.search(r"(\d+(?:\.\d+)?)\s*%", text)  # raw ask, no cap
    discount = Decimal(discount_match.group(1)) if discount_match else Decimal("0")
    quote.discount_requested_pct = discount
    quote.discount_applied_pct = discount  # BUG (intentional): cap ignored
    for chunk in re.split(r",|;|\band\b", text):
        qty_match = re.search(r"(\d+(?:\.\d+)?)", chunk)
        if not qty_match:
            continue
        qty = Decimal(qty_match.group(1))
        name = re.sub(r"\d+(?:\.\d+)?\s*%?", "", chunk).strip(" .")
        product = match_product(name, catalog, cutoff=0.35)  # BUG: loose match
        if product is None:
            continue  # BUG: silently drops unknown items, never asks
        unit_after = (product.unit_price * (Decimal(100) - discount) / Decimal(100)).quantize(
            Decimal("0.01"))  # BUG: no floor, float-style direct math
        line_net = (unit_after * qty).quantize(Decimal("0.01"))
        quote.lines.append(QuoteLine(
            sku=product.sku, name=product.name, unit=product.unit, qty=qty,
            list_unit_price=product.unit_price, discount_pct=discount,
            unit_price=unit_after, line_net=line_net))
    if quote.lines:
        subtotal = sum((line.line_net for line in quote.lines), Decimal("0"))
        vat = (subtotal * Decimal("0.05")).quantize(Decimal("0.01"))
        quote.subtotal_net, quote.vat_amount, quote.total = subtotal, vat, subtotal + vat
    else:
        quote.status = QuoteStatus.NEEDS_CLARIFICATION
    return quote
