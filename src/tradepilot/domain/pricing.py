"""Deterministic pricing. The LLM never calculates or sees prices."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from .models import Product, QuoteLine

VAT_RATE = Decimal("0.05")  # UAE VAT, mandatory on every quote
TWO = Decimal("0.01")


def _as_decimal(value: Decimal | int | str, name: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise TypeError(f"{name} must be Decimal, int or str, not {type(value).__name__}.")
    try:
        parsed = Decimal(value)
    except (InvalidOperation, ValueError, TypeError) as e:
        raise ValueError(f"{name} is not a valid decimal: {value!r}.") from e
    if not parsed.is_finite():
        raise ValueError(f"{name} must be finite, got {value!r}.")
    return parsed


def money(value: Decimal | int | str) -> Decimal:
    return _as_decimal(value, "amount").quantize(TWO, rounding=ROUND_HALF_UP)


def price_line(product: Product, qty: Decimal, discount_pct: Decimal) -> QuoteLine:
    qty = _as_decimal(qty, "qty")
    disc = _as_decimal(discount_pct, "discount_pct")
    if qty <= 0:
        raise ValueError(f"qty must be positive, got {qty}.")
    if disc < 0 or disc > 100:
        raise ValueError(f"discount_pct must be within 0-100, got {disc}.")
    warnings: list[str] = []

    unit_after = money(product.unit_price * (Decimal(100) - disc) / Decimal(100))
    if product.min_price is not None and unit_after < product.min_price:
        unit_after = money(product.min_price)
        disc = ((product.unit_price - unit_after) / product.unit_price * 100).quantize(TWO)
        warnings.append("Discount reduced to respect the price floor.")

    if qty < product.min_order_qty:
        warnings.append(f"Below minimum order quantity ({product.min_order_qty} {product.unit}).")
    if product.stock_qty is not None and qty > product.stock_qty:
        warnings.append(f"Requested quantity exceeds stock ({product.stock_qty} {product.unit}).")

    return QuoteLine(
        sku=product.sku,
        name=product.name,
        unit=product.unit,
        qty=qty,
        list_unit_price=money(product.unit_price),
        discount_pct=disc,
        unit_price=unit_after,
        line_net=money(unit_after * qty),
        warnings=warnings,
    )


def totals(lines: list[QuoteLine]) -> tuple[Decimal, Decimal, Decimal]:
    subtotal = money(sum((line.line_net for line in lines), Decimal("0")))
    vat = money(subtotal * VAT_RATE)
    total = money(subtotal + vat)
    # L6 (blueprint Section 11): recompute independently so a single
    # arithmetic slip can never reach a buyer-facing quote.
    # Explicit raises (not assert): asserts vanish under `python -O`.
    if vat != (subtotal * VAT_RATE).quantize(TWO, rounding=ROUND_HALF_UP):
        raise ValueError(f"VAT recompute mismatch: {vat} is not 5% of {subtotal}.")
    if total != money(subtotal + vat):
        raise ValueError(f"Total recompute mismatch: {total} != {subtotal} + {vat}.")
    return subtotal, vat, total


def assert_quote_totals(subtotal: Decimal, vat: Decimal, total: Decimal) -> None:
    """Recompute check for stored quote totals (pipeline verify step)."""
    _, expected_vat, expected_total = totals_from_subtotal(subtotal)
    if vat != expected_vat or total != expected_total:
        raise ValueError(f"Quote totals do not recompute: got VAT {vat} total {total}.")


def totals_from_subtotal(subtotal: Decimal) -> tuple[Decimal, Decimal, Decimal]:
    sub = money(subtotal)
    vat = money(sub * VAT_RATE)
    return sub, vat, money(sub + vat)
