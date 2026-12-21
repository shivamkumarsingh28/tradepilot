"""Generate tenant price lists: 30-60 SKUs each, 3 native formats, seeded.

Reads configs/tenants/*.yaml (source of truth for columns, units, FX) and
writes the raw client-format files the adapters consume. Deterministic:
same SEED always produces the same catalogs (faker-free, stdlib only).
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

from tradepilot.tenants import load_all_tenant_configs

SEED = 20261211
SKU_TARGET = {"gulf_build": 48, "desert_foods": 36, "emirates_tech": 40}

# Family pools: (stem, units, base-price range in tenant currency, alias words).
FAMILIES: dict[str, list[tuple[str, list[str], tuple[float, float], list[str]]]] = {
    "gulf_build": [
        ("Cement 50kg", ["BAG"], (16.0, 22.0), ["cement", "opc cement", "اسمنت"]),
        ("Steel Rebar {d}mm", ["PC"], (24.0, 48.0), ["rebar", "steel bar", "حديد"]),
        ("Washed Sand", ["TON"], (140.0, 190.0), ["sand", "رمل"]),
        ("Concrete Block {d} inch", ["PC"], (2.6, 4.2), ["block", "بلوك"]),
        ("PVC Pipe {d}mm", ["PC"], (30.0, 60.0), ["pvc pipe", "drain pipe"]),
        ("Tile Adhesive 25kg", ["BAG"], (20.0, 28.0), ["tile adhesive", "tile glue"]),
        ("Exterior Paint 20L", ["PC"], (180.0, 240.0), ["paint", "emulsion"]),
    ],
    "desert_foods": [
        ("Basmati Rice 25kg", ["bag"], (24.0, 32.0), ["rice", "basmati", "أرز"]),
        ("Sunflower Oil 18L", ["carton"], (28.0, 36.0), ["oil", "cooking oil", "زيت"]),
        ("White Sugar 50kg", ["bag"], (22.0, 27.0), ["sugar", "سكر"]),
        ("Milk Powder 1kg", ["carton"], (5.5, 7.5), ["milk powder", "milk", "حليب"]),
        ("Black Tea 5kg", ["carton"], (18.0, 24.0), ["tea", "شاي"]),
        ("Pasta 20x500g", ["carton"], (12.0, 16.0), ["pasta", "معكرونة"]),
    ],
    "emirates_tech": [
        ("Laptop 14 inch i5", ["STK"], (1100.0, 1500.0), ["laptop", "لاب توب", "लेपटॉप"]),
        ("Laser Printer A4", ["STK"], (300.0, 420.0), ["printer", "طابعة", "प्रिंटर"]),
        ("Network Cable 100m", ["STK"], (24.0, 36.0), ["network cable", "cable", "كيبل"]),
        ("Monitor 24 inch", ["STK"], (160.0, 230.0), ["monitor", "شاشة", "मॉनिटर"]),
        ("SSD 1TB", ["STK"], (80.0, 120.0), ["ssd", "hard disk"]),
        ("Office Chair", ["STK"], (140.0, 210.0), ["chair", "كرسي", "कुर्सी"]),
    ],
}


def _family_rows(tenant_id: str, families, rng: random.Random, target: int) -> list[dict]:
    rows: list[dict] = []
    counter = 0
    prefix = {"gulf_build": "GB", "desert_foods": "DF", "emirates_tech": "ET"}[tenant_id]
    while len(rows) < target:
        for stem, units, (lo, hi), aliases in families:
            if len(rows) >= target:
                break
            counter += 1
            diameter = rng.choice([6, 8, 10, 12, 16, 20, 110, 160])
            # Unique names: grade/variant suffix keeps every product distinguishable.
            grade = rng.choice(["Standard", "Premium", "Economy", "Plus"])
            base = stem.format(d=diameter) if "{d}" in stem else stem
            name = f"{base} {grade} {counter}"
            price = round(rng.uniform(lo, hi), 2)
            floor = round(price * rng.uniform(0.85, 0.92), 2)
            rows.append({
                "sku": f"{prefix}-{counter:04d}",
                "name": name,
                "unit": rng.choice(units),
                "unit_price": f"{price:.2f}",
                "min_price": f"{floor:.2f}",
                "min_order_qty": str(rng.choice([1, 2, 5, 10, 20, 50, 100, 500])),
                "stock_qty": str(rng.choice([0, 50, 200, 800, 1500, 5000, 20000])),
                "lead_time_days": str(rng.choice([1, 2, 3, 5])),
                "aliases": ";".join([aliases[0], *rng.sample(aliases[1:], k=min(2, len(aliases) - 1))] if len(aliases) > 1 else aliases),
            })
    return rows


def _write_csv_source(config, rows: list[dict], path: Path) -> None:
    source = config.data_source
    inv_map = {canon: src for canon, src in source.field_map.items()}
    reverse_units = {v: k for k, v in source.unit_map.items()}
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(source.field_map.values()),
                                delimiter=source.delimiter)
        writer.writeheader()
        for row in rows:
            out: dict[str, str] = {}
            for canon, cell in row.items():
                src_col = inv_map.get(canon)
                if src_col is None:
                    continue
                if canon == "unit":
                    cell = reverse_units.get(cell, cell)
                if canon in ("unit_price", "min_price") and source.decimal_comma:
                    cell = cell.replace(".", ",")
                if canon == "aliases" and source.decimal_comma:
                    cell = cell.replace(";", "|")
                out[src_col] = cell
            writer.writerow(out)


def _nested_set(item: dict, dotted: str, value: object) -> None:
    parts = dotted.split(".")
    for part in parts[:-1]:
        item = item.setdefault(part, {})
    item[parts[-1]] = value


def _write_json_source(config, rows: list[dict], path: Path) -> None:
    source = config.data_source
    products = []
    for row in rows:
        item: dict = {}
        for canon, dotted in source.field_map.items():
            cell = row.get(canon, "")
            if canon in ("unit_price", "min_price", "min_order_qty", "stock_qty", "lead_time_days"):
                cell = float(cell) if "." in cell else int(cell)
            elif canon == "aliases":
                cell = [a for a in cell.split(";") if a]
            elif canon == "unit":
                reverse = {v: k for k, v in source.unit_map.items()}
                cell = reverse.get(cell, cell)
            _nested_set(item, dotted, cell)
        products.append(item)
    path.write_text(json.dumps({"products": products}, ensure_ascii=False, indent=1), encoding="utf-8")


def generate(root: Path = Path("."), seed: int = SEED) -> dict[str, Path]:
    """Regenerate all tenant price lists from YAML configs. Returns written paths."""
    rng = random.Random(seed)
    configs = load_all_tenant_configs(root / "configs" / "tenants")
    written: dict[str, Path] = {}
    for tenant_id, config in configs.items():
        rows = _family_rows(tenant_id, FAMILIES[tenant_id], rng, SKU_TARGET[tenant_id])
        rel = Path(config.data_source.path)
        out_path = root / rel
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if config.data_source.type == "json":
            _write_json_source(config, rows, out_path)
        else:
            _write_csv_source(config, rows, out_path)
        written[tenant_id] = out_path
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate seeded tenant price lists.")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    for tenant_id, path in generate(args.root, args.seed).items():
        print(f"{tenant_id}: {path}")


if __name__ == "__main__":
    main()
