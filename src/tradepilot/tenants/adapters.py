"""Tenant adapters: raw client format -> canonical Product list.

Each adapter reads one source *shape* (CSV with mapped columns, nested JSON,
semicolon CSV with decimal commas) driven entirely by TenantConfig.
No adapter knows any tenant name; tenancy lives in YAML files only.
"""
from __future__ import annotations

import csv
import io
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from ..domain.models import Product
from . import TenantConfig

_MISSING = object()


def load_tenant_catalog(config: TenantConfig, base_dir: str | Path = ".") -> list[Product]:
    """Read a tenant's raw price list into canonical Products (prices in AED)."""
    source_path = Path(base_dir) / config.data_source.path
    raw_text = source_path.read_text(encoding="utf-8-sig")
    kind = config.data_source.type
    if kind == "json":
        rows = _apply_field_map(
            _rows_from_json(raw_text),
            config.data_source.field_map,
            config.data_source.alias_separator,
        )
    elif kind in ("csv", "csv_semicolon"):
        rows = _rows_from_csv(raw_text, config)
    else:  # pragma: no cover - schema Literal already restricts this
        raise ValueError(f"Unknown data source type: {kind}.")
    products = [_canonical_row(r, config) for r in rows]
    if not products:
        raise ValueError(f"Price list {source_path} has no product rows.")
    skus = [p.sku for p in products]
    if len(set(skus)) != len(skus):
        raise ValueError(f"Price list {source_path} has duplicate skus.")
    return products


def _rows_from_csv(raw_text: str, config: TenantConfig) -> list[dict[str, str]]:
    source = config.data_source
    reader = csv.DictReader(io.StringIO(raw_text), delimiter=source.delimiter)
    mapped = _apply_field_map(list(reader), source.field_map, source.alias_separator)
    if source.decimal_comma:
        for row in mapped:
            for field in ("unit_price", "min_price"):
                if row.get(field):
                    row[field] = row[field].replace(".", "").replace(",", ".")
    return mapped


def _rows_from_json(raw_text: str) -> list[dict[str, Any]]:
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON price list: {e}.") from e
    data = payload.get("products", payload) if isinstance(payload, dict) else payload
    if not isinstance(data, list):
        raise ValueError("JSON price list must hold a list of products (or {'products': [...]}).")
    return [dict(item) for item in data]


def _lookup_dotted(item: dict[str, Any], dotted: str) -> Any:
    value: Any = item
    for part in dotted.split("."):
        if not isinstance(value, dict) or part not in value:
            return _MISSING
        value = value[part]
    return value


def _apply_field_map(
    rows: list[dict[str, Any]], field_map: dict[str, str], alias_separator: str
) -> list[dict[str, str]]:
    canonical: list[dict[str, str]] = []
    for row in rows:
        out: dict[str, str] = {}
        for canonical_name, source_name in field_map.items():
            value = _lookup_dotted(row, source_name) if "." in source_name else row.get(source_name, _MISSING)
            if value is _MISSING or value is None:
                continue
            if isinstance(value, list):
                value = alias_separator.join(str(v) for v in value)
            out[canonical_name] = str(value)
        canonical.append(out)
    return canonical


def _money_aed(cell: str, fx: Decimal, field: str, sku: str) -> Decimal:
    try:
        amount = Decimal(cell.strip())
    except (InvalidOperation, ValueError, AttributeError) as e:
        raise ValueError(f"sku {sku!r}: {field} is not a number: {cell!r}.") from e
    if not amount.is_finite():
        raise ValueError(f"sku {sku!r}: {field} must be finite.")
    converted = (amount * fx).quantize(Decimal("0.01"))
    if converted <= 0:
        raise ValueError(f"sku {sku!r}: {field} must be positive after FX, got {converted}.")
    return converted


def _canonical_row(row: dict[str, str], config: TenantConfig) -> Product:
    source = config.data_source
    sku = (row.get("sku") or "").strip()
    if not sku:
        raise ValueError("A price-list row is missing its sku.")
    name = (row.get("name") or "").strip()
    if not name:
        raise ValueError(f"sku {sku!r}: name is required.")
    raw_unit = (row.get("unit") or "").strip()
    unit = source.unit_map.get(raw_unit, source.unit_map.get(raw_unit.upper(), raw_unit)).strip()
    if not unit:
        raise ValueError(f"sku {sku!r}: unit is required.")
    fx = Decimal(config.fx_to_aed)
    if not fx.is_finite() or fx <= 0:
        raise ValueError(f"Tenant {config.tenant_id!r}: fx_to_aed must be positive, got {fx}.")
    if not (row.get("unit_price") or "").strip():
        raise ValueError(f"sku {sku!r}: unit_price is required.")
    unit_price = _money_aed(row["unit_price"], fx, "unit_price", sku)
    min_price = None
    if (row.get("min_price") or "").strip():
        min_price = _money_aed(row["min_price"], fx, "min_price", sku)
        if min_price > unit_price:
            raise ValueError(f"sku {sku!r}: min_price {min_price} exceeds unit_price {unit_price}.")
    min_order_qty = Decimal("1")
    if (row.get("min_order_qty") or "").strip():
        try:
            min_order_qty = Decimal(row["min_order_qty"].strip())
        except InvalidOperation as e:
            raise ValueError(f"sku {sku!r}: min_order_qty is not a number.") from e
        if not min_order_qty.is_finite() or min_order_qty <= 0:
            raise ValueError(f"sku {sku!r}: min_order_qty must be positive.")
    stock_qty = None
    if (row.get("stock_qty") or "").strip():
        try:
            stock_qty = Decimal(row["stock_qty"].strip())
        except InvalidOperation as e:
            raise ValueError(f"sku {sku!r}: stock_qty is not a number.") from e
        if not stock_qty.is_finite() or stock_qty < 0:
            raise ValueError(f"sku {sku!r}: stock_qty cannot be negative.")
    lead_time_days = 1
    if (row.get("lead_time_days") or "").strip():
        try:
            lead_time_days = int(Decimal(row["lead_time_days"].strip()))
        except (InvalidOperation, ValueError) as e:
            raise ValueError(f"sku {sku!r}: lead_time_days must be a whole number.") from e
        if lead_time_days < 0:
            raise ValueError(f"sku {sku!r}: lead_time_days cannot be negative.")
    aliases = [a.strip() for a in (row.get("aliases") or "").replace("|", source.alias_separator).split(source.alias_separator) if a.strip()]
    return Product(
        sku=sku, name=name, unit=unit, unit_price=unit_price, min_price=min_price,
        min_order_qty=min_order_qty, stock_qty=stock_qty,
        lead_time_days=lead_time_days, aliases=aliases,
    )
