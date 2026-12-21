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
    """Fuzzy match free text to a catalog product (name and aliases).

    Specificity wins: an exact name hit beats a shared-alias substring, and
    longer substring hits beat shorter ones. First-in-catalog order is only
    the final tiebreak, so near-duplicate catalogs resolve deterministically.
    """
    q = query.lower().strip()
    if len(q) <= 2:
        return None
    best: tuple[tuple[float, int, int], Optional[Product]] = ((0.0, 0, 0), None)
    runner_up: tuple[tuple[float, int, int], Optional[Product]] = ((0.0, 0, 0), None)
    for rank, p in enumerate(products):
        for cand in [p.name.lower(), *[a.lower() for a in p.aliases]]:
            if q == cand:
                key = (3.0, len(cand), -rank)
            elif _specific_substring(q, cand):
                key = (2.0, len(cand), -rank)
            else:
                ratio = SequenceMatcher(None, q, cand).ratio()
                key = (ratio, len(cand), -rank)
            if key > best[0]:
                runner_up, best = best, (key, p)
            elif key > runner_up[0] and key[0] >= cutoff:
                runner_up = (key, p)
    (tier, _, _), product = best
    if product is None or tier < cutoff:
        return None
    # Ambiguity: two different products score nearly the same *within one
    # tier* -> ask, don't guess. Cross-tier gaps (exact vs fuzzy) are decisive.
    if runner_up[1] is not None and runner_up[1].sku != product.sku:
        if best[0][0] == runner_up[0][0] and best[0][0] < 2.0:
            if best[0][0] - runner_up[0][0] < 0.05:
                return None
    return product


def _specific_substring(q: str, cand: str) -> bool:
    """Substring hits count only when the candidate explains enough of the query.

    Without this, a generic 5-letter alias ('block') outranks a 92%-similar
    full product name, and near-duplicate catalogs mis-resolve.
    """
    if cand in q:
        return len(cand) / len(q) >= 0.3
    if q in cand:
        return len(q) / len(cand) >= 0.5 or len(q) >= 8
    return False
