"""Price-sheet upload gate: parse, validate, stage, verify.

A sheet only becomes the live catalog after explicit verification.
Anything with row errors is REJECTED outright; a clean sheet is STAGED,
and verify() additionally demands owner acknowledgement of every warning
(price swing >= 30%, added/removed SKUs) before it may go live.
Pure functions, no I/O: the API/persistence layers (later phases) own
storage, this module owns the rules.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Collection
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, Field

from .models import Product

REQUIRED_COLUMNS = ("sku", "name", "unit", "unit_price")
OPTIONAL_COLUMNS = ("min_price", "min_order_qty", "stock_qty", "lead_time_days", "aliases")
PRICE_CHANGE_WARN_PCT = Decimal("30")  # blueprint Section 15: warn at >= 30%


class PriceSheetIssue(BaseModel):
    row: int | None = None  # 1-based CSV line number; None = sheet-level
    sku: str | None = None
    field: str | None = None
    message: str = ""
    key: str = ""  # stable key the owner acknowledges, e.g. "price-change:CEM-50"


class StagedPriceSheet(BaseModel):
    source_name: str
    status: Literal["STAGED", "REJECTED"] = "STAGED"
    products: list[Product] = Field(default_factory=list)
    errors: list[PriceSheetIssue] = Field(default_factory=list)
    warnings: list[PriceSheetIssue] = Field(default_factory=list)


def _parse_decimal(cell: str, field: str, row: int, sku: str | None) -> Decimal:
    try:
        value = Decimal(cell.strip())
    except (InvalidOperation, ValueError, AttributeError) as e:
        raise ValueError(f"row {row}: {field} is not a number: {cell!r}.") from e
    if not value.is_finite():
        raise ValueError(f"row {row}: {field} must be finite.")
    if value.as_tuple().exponent < -2:
        raise ValueError(f"row {row}: {field} has more than 2 decimal places: {cell!r}.")
    return value


def parse_price_sheet_csv(text: str, source_name: str) -> StagedPriceSheet:
    """Parse canonical CSV and validate every row. Errors -> REJECTED, else STAGED."""
    sheet = StagedPriceSheet(source_name=source_name)
    try:
        rows = list(csv.DictReader(io.StringIO(text)))
    except csv.Error as e:
        sheet.errors.append(PriceSheetIssue(message=f"Could not parse CSV: {e}."))
        sheet.status = "REJECTED"
        return sheet
    if not rows:
        sheet.errors.append(PriceSheetIssue(message="Price sheet has no product rows."))
        sheet.status = "REJECTED"
        return sheet
    missing = [c for c in REQUIRED_COLUMNS if c not in (rows[0] or {})]
    if missing:
        sheet.errors.append(PriceSheetIssue(message=f"Missing required columns: {', '.join(missing)}."))
        sheet.status = "REJECTED"
        return sheet
    if not rows:
        sheet.errors.append(PriceSheetIssue(message="Price sheet has no product rows."))
        sheet.status = "REJECTED"
        return sheet
    seen: dict[str, int] = {}  # sku -> first row number
    for lineno, row in enumerate(rows, start=2):
        sku = (row.get("sku") or "").strip()
        try:
            product = _parse_row(row, lineno, seen, sku)
        except ValueError as e:
            sheet.errors.append(PriceSheetIssue(row=lineno, sku=sku or None, message=str(e)))
            continue
        if sku in seen:
            sheet.errors.append(PriceSheetIssue(
                row=lineno, sku=sku, field="sku",
                message=f"Duplicate sku {sku!r} (first seen at row {seen[sku]})."))
            continue
        seen[sku] = lineno
        sheet.products.append(product)
    if sheet.errors:
        sheet.status = "REJECTED"
        sheet.products = []
    return sheet


def _parse_row(row: dict[str, str | None], lineno: int, seen: dict[str, int], sku: str) -> Product:
    if not sku:
        raise ValueError(f"row {lineno}: sku is required.")
    name = (row.get("name") or "").strip()
    if not name:
        raise ValueError(f"row {lineno}: name is required.")
    unit = (row.get("unit") or "").strip()
    if not unit:
        raise ValueError(f"row {lineno}: unit is required.")
    unit_price = _parse_decimal(row.get("unit_price") or "", "unit_price", lineno, sku)
    if unit_price <= 0:
        raise ValueError(f"row {lineno}: unit_price must be positive, got {unit_price}.")
    min_price = None
    if (row.get("min_price") or "").strip():
        min_price = _parse_decimal(row["min_price"] or "", "min_price", lineno, sku)
        if min_price <= 0:
            raise ValueError(f"row {lineno}: min_price must be positive, got {min_price}.")
        if min_price > unit_price:
            raise ValueError(f"row {lineno}: min_price {min_price} exceeds unit_price {unit_price}.")
    min_order_qty = Decimal("1")
    if (row.get("min_order_qty") or "").strip():
        min_order_qty = _parse_decimal(row["min_order_qty"] or "", "min_order_qty", lineno, sku)
        if min_order_qty <= 0:
            raise ValueError(f"row {lineno}: min_order_qty must be positive, got {min_order_qty}.")
    stock_qty = None
    if (row.get("stock_qty") or "").strip():
        stock_qty = _parse_decimal(row["stock_qty"] or "", "stock_qty", lineno, sku)
        if stock_qty < 0:
            raise ValueError(f"row {lineno}: stock_qty cannot be negative, got {stock_qty}.")
    lead_time_days = 1
    if (row.get("lead_time_days") or "").strip():
        try:
            lead_time_days = int((row["lead_time_days"] or "").strip())
        except ValueError as e:
            raise ValueError(f"row {lineno}: lead_time_days must be a whole number.") from e
        if lead_time_days < 0:
            raise ValueError(f"row {lineno}: lead_time_days cannot be negative.")
    aliases = [a.strip() for a in (row.get("aliases") or "").split(";") if a.strip()]
    return Product(
        sku=sku, name=name, unit=unit, unit_price=unit_price, min_price=min_price,
        min_order_qty=min_order_qty, stock_qty=stock_qty,
        lead_time_days=lead_time_days, aliases=aliases,
    )


def diff_against_live(staged: list[Product], live: list[Product]) -> list[PriceSheetIssue]:
    """Compare a staged sheet with the live catalog. Every surprise is a warning."""
    warnings: list[PriceSheetIssue] = []
    live_by_sku = {p.sku: p for p in live}
    staged_by_sku = {p.sku: p for p in staged}
    for product in staged:
        old = live_by_sku.get(product.sku)
        if old is None:
            warnings.append(PriceSheetIssue(
                sku=product.sku, message=f"New sku {product.sku!r} not in the live catalog.",
                key=f"new-sku:{product.sku}"))
        elif old.unit_price == 0 or product.unit_price == 0:
            warnings.append(PriceSheetIssue(
                sku=product.sku, message=f"Zero price involved for {product.sku!r}; check manually.",
                key=f"price-change:{product.sku}"))
        else:
            change = abs(product.unit_price - old.unit_price) / old.unit_price * 100
            if change >= PRICE_CHANGE_WARN_PCT:
                warnings.append(PriceSheetIssue(
                    sku=product.sku,
                    message=(f"Price of {product.sku!r} changed {change:.1f}% "
                             f"({old.unit_price} -> {product.unit_price}); needs owner acknowledgement."),
                    key=f"price-change:{product.sku}"))
    for sku in live_by_sku:
        if sku not in staged_by_sku:
            warnings.append(PriceSheetIssue(
                sku=sku, message=f"Sku {sku!r} dropped from the new sheet; open quotes may reference it.",
                key=f"removed-sku:{sku}"))
    return warnings


def verify_staged(
    sheet: StagedPriceSheet,
    live: list[Product],
    acknowledged: Collection[str] = (),
) -> list[Product]:
    """Release a STAGED sheet to live. Raises unless clean and fully acknowledged."""
    if sheet.status == "REJECTED" or sheet.errors:
        raise ValueError(f"Price sheet {sheet.source_name!r} has errors and cannot go live.")
    warnings = list(sheet.warnings) + diff_against_live(sheet.products, live)
    missing = {w.key for w in warnings} - set(acknowledged)
    if missing:
        raise ValueError(
            "Unacknowledged price-sheet warnings: " + ", ".join(sorted(missing)) + ".")
    return sheet.products
