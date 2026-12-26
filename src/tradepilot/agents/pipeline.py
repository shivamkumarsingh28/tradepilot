"""Orchestrator: inquiry -> quote draft -> owner approval.

Steps: mask PII -> extract -> match catalog -> apply discount policy ->
price deterministically -> draft. Nothing is sent until the owner approves.
"""
from __future__ import annotations

import uuid

from ..domain.catalog import match_product
from ..domain.models import Product, Quote, QuoteStatus
from ..domain.policy import Action, DiscountPolicy
from ..domain.pricing import price_line, totals
from ..security.pii import mask_text
from .extractor import Extractor, RuleBasedExtractor

# Canonical unit families: buyer wording maps into one family; cross-family
# quantities (tons for bag goods) must clarify, never silently convert.
UNIT_FAMILIES = {
    "bag": "mass-pack", "bags": "mass-pack", "bori": "mass-pack",
    "pcs": "count", "pc": "count", "piece": "count", "pieces": "count",
    "kg": "mass", "ton": "mass", "tons": "mass", "tonne": "mass", "tonnes": "mass",
    "box": "pack", "boxes": "pack", "bucket": "pack", "buckets": "pack",
    "carton": "pack", "cartons": "pack", "roll": "pack", "rolls": "pack",
    "l": "volume", "ltr": "volume", "litre": "volume", "liter": "volume",
    "m": "length", "meter": "length", "metre": "length",
}


def _units_conflict(asked: str, catalog_unit: str) -> bool:
    asked_family = UNIT_FAMILIES.get(asked.lower())
    catalog_family = UNIT_FAMILIES.get(catalog_unit.lower())
    if asked_family is None or catalog_family is None:
        return False  # unknown wording -> matcher/clarify path decides, not us
    return asked_family != catalog_family


def handle_inquiry(
    text: str,
    catalog: list[Product],
    policy: DiscountPolicy | None = None,
    extractor: Extractor | None = None,
) -> Quote:
    policy = policy or DiscountPolicy()
    extractor = extractor or RuleBasedExtractor()

    masked, _vault = mask_text(text)  # the model only ever sees the masked text
    inquiry = extractor.extract(masked)

    quote = Quote(id=f"Q-{uuid.uuid4().hex[:8].upper()}", status=QuoteStatus.PENDING_APPROVAL)
    quote.discount_requested_pct = inquiry.discount_request_pct

    decision = policy.evaluate(inquiry.discount_request_pct)
    quote.discount_applied_pct = decision.approved_pct
    if inquiry.discount_request_pct is not None:
        quote.notes.append(decision.reason)
    escalate = decision.action == Action.ESCALATE

    if not inquiry.items:
        quote.status = QuoteStatus.NEEDS_CLARIFICATION
        quote.questions.append("Which products and quantities do you need?")
        return quote

    for item in inquiry.items:
        product = match_product(item.raw_text, catalog)
        if product is None:
            quote.questions.append(f"Could you confirm the exact product/spec for '{item.raw_text}'?")
            continue
        if item.qty is None:
            quote.questions.append(f"How many {product.unit} of {product.name} do you need?")
            continue
        if item.unit and _units_conflict(item.unit, product.unit):
            quote.questions.append(
                f"'{product.name}' is sold per {product.unit}, not {item.unit}. "
                f"How many {product.unit} do you need?")
            continue
        line = price_line(product, item.qty, decision.approved_pct)
        quote.lines.append(line)
        quote.notes.extend(f"{line.sku}: {w}" for w in line.warnings)

    if quote.questions:
        quote.status = QuoteStatus.NEEDS_CLARIFICATION
    if quote.lines:
        quote.subtotal_net, quote.vat_amount, quote.total = totals(quote.lines)
    if escalate:
        quote.notes.append("ESCALATED: owner must review the discount before sending.")
    return quote


def approve(quote: Quote, valid_days: int = 7) -> Quote:
    if quote.status != QuoteStatus.PENDING_APPROVAL:
        raise ValueError(f"Cannot approve a quote in status {quote.status}.")
    quote.status = QuoteStatus.APPROVED
    quote.notes.append(f"Quote valid for {valid_days} days.")  # F10: static display
    return quote


def reject(quote: Quote) -> Quote:
    quote.status = QuoteStatus.REJECTED
    return quote


def render_quote_text(quote: Quote) -> str:
    rows = [f"- {ln.name}: {ln.qty} {ln.unit} x AED {ln.unit_price} = AED {ln.line_net}" for ln in quote.lines]
    return "\n".join(
        [f"Quotation {quote.id}", *rows,
         f"Subtotal: AED {quote.subtotal_net}",
         f"VAT (5%): AED {quote.vat_amount}",
         f"Total: AED {quote.total}"]
    )
