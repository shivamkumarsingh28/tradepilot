"""Deterministic pricing. The LLM never calculates or sees prices."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from .models import Product, QuoteLine

VAT_RATE = Decimal("0.05")  # UAE VAT, mandatory on every quote
TWO = Decimal("0.01")


def money(value: Decimal | int | str) -> Decimal:
    return Decimal(value).quantize(TWO, rounding=ROUND_HALF_UP)


def price_line(product: Product, qty: Decimal, discount_pct: Decimal) -> QuoteLine:
    qty = Decimal(qty)
    disc = Decimal(discount_pct)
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
    return subtotal, vat, money(subtotal + vat)
