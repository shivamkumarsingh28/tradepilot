from __future__ import annotations

import csv
from decimal import Decimal
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

from .models import Product


def load_catalog(path: str | Path) -> list[Product]:
    products: list[Product] = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            products.append(
                Product(
                    sku=row["sku"],
                    name=row["name"],
                    unit=row["unit"],
                    unit_price=Decimal(row["unit_price"]),
                    min_price=Decimal(row["min_price"]) if row.get("min_price") else None,
                    min_order_qty=Decimal(row.get("min_order_qty") or "1"),
                    stock_qty=Decimal(row["stock_qty"]) if row.get("stock_qty") else None,
                    lead_time_days=int(row.get("lead_time_days") or 1),
                    aliases=[a.strip() for a in (row.get("aliases") or "").split(";") if a.strip()],
                )
            )
    return products


def match_product(query: str, products: list[Product], cutoff: float = 0.62) -> Optional[Product]:
    """Fuzzy match free text to a catalog product (name and aliases)."""
    q = query.lower().strip()
    best: tuple[float, Optional[Product]] = (0.0, None)
    for p in products:
        for cand in [p.name.lower(), *[a.lower() for a in p.aliases]]:
            score = 1.0 if (cand in q or q in cand) and len(q) > 2 else SequenceMatcher(None, q, cand).ratio()
            if score > best[0]:
                best = (score, p)
    return best[1] if best[0] >= cutoff else None
