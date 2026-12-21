"""P1c tests: one codebase, three tenants, zero tenant branches.

Every test loads YAML configs + source files and asserts canonical output
(same Product schema, prices in AED). If a test ever needs to name a
tenant to pick a code path, the design has failed: only data differs.
"""
from decimal import Decimal
from pathlib import Path

import pytest

from tradepilot.domain.pricing import money
from tradepilot.tenants import load_all_tenant_configs, load_tenant_config
from tradepilot.tenants.adapters import load_tenant_catalog

ROOT = Path(__file__).resolve().parents[1]


def configs() -> dict:
    return load_all_tenant_configs(ROOT / "configs" / "tenants")


def test_all_three_configs_load_with_expected_policies():
    all_configs = configs()
    assert set(all_configs) == {"gulf_build", "desert_foods", "emirates_tech"}
    assert all_configs["gulf_build"].policies.max_discount_pct == Decimal("8")
    assert all_configs["desert_foods"].policies.max_discount_pct == Decimal("5")
    assert all_configs["emirates_tech"].policies.max_discount_pct == Decimal("10")
    assert all_configs["desert_foods"].rules.forbid_delivery_date_promise is True
    assert all_configs["emirates_tech"].policies.owner_review_above_aed == Decimal("100000")


def test_all_catalogs_load_as_canonical_aed_products():
    for tenant_id, config in configs().items():
        products = load_tenant_catalog(config, base_dir=ROOT)
        assert len(products) >= 4, tenant_id
        for product in products:
            assert product.sku and product.name and product.unit, tenant_id
            assert product.unit_price == money(product.unit_price), tenant_id
            if product.min_price is not None:
                assert product.min_price <= product.unit_price, tenant_id


def test_csv_column_and_unit_mapping():
    config = load_tenant_config(ROOT / "configs" / "tenants" / "gulf_build.yaml")
    products = load_tenant_catalog(config, base_dir=ROOT)
    assert len(products) == 48  # seeded generator output
    cement = next(p for p in products if "cement" in [a.lower() for a in p.aliases])
    assert cement.unit == "bag"  # BAG -> bag via unit_map
    assert cement.unit_price == money(cement.unit_price)  # already AED, 2 decimals


def test_nested_json_with_dotted_paths_and_fx():
    config = load_tenant_config(ROOT / "configs" / "tenants" / "desert_foods.yaml")
    products = load_tenant_catalog(config, base_dir=ROOT)
    assert len(products) == 36
    rice = next(p for p in products if "basmati" in [a.lower() for a in p.aliases])
    assert rice.unit == "bag" and rice.min_order_qty >= 1
    assert rice.unit_price == money(rice.unit_price)  # USD x 3.6725, quantized to fils
    assert rice.min_price is not None and rice.min_price <= rice.unit_price


def test_semicolon_decimal_comma_with_fx():
    config = load_tenant_config(ROOT / "configs" / "tenants" / "emirates_tech.yaml")
    products = load_tenant_catalog(config, base_dir=ROOT)
    assert len(products) == 40
    laptop = next(p for p in products if "laptop" in p.name.lower())
    assert laptop.unit == "pcs"  # STK -> pcs via unit_map
    assert laptop.unit_price == money(laptop.unit_price)
    assert any("lap" in a.lower() for a in [laptop.name, *laptop.aliases])


def test_source_value_ranges_survive_fx_and_comma_conversion():
    import json as _json
    from decimal import Decimal as D

    raw = _json.loads((ROOT / "data" / "tenants" / "desert_foods" / "price_list.json").read_text(encoding="utf-8"))
    first = raw["products"][0]
    assert first["price"]["usd"] > 0  # raw source is USD, adapter converts to AED
    config = load_tenant_config(ROOT / "configs" / "tenants" / "desert_foods.yaml")
    products = load_tenant_catalog(config, base_dir=ROOT)
    match = next(p for p in products if p.sku == "DF-0001")
    expected = (D(str(first["price"]["usd"])) * D("3.6725")).quantize(D("0.01"))
    assert match.unit_price == expected


def test_garbage_rows_raise_instead_of_silent_default():
    import copy

    config = load_tenant_config(ROOT / "configs" / "tenants" / "gulf_build.yaml")
    bad = copy.deepcopy(config)
    bad.data_source.path = "data/sample/catalog.csv"  # wrong columns for this field_map
    with pytest.raises(ValueError):
        load_tenant_catalog(bad, base_dir=ROOT)


def test_no_tenant_name_in_agent_or_domain_code():
    haystacks = []
    for path in (ROOT / "src" / "tradepilot").rglob("*.py"):
        if "tenants" in path.parts:
            continue  # config/adapters are *allowed* to be tenant-aware: that is their job
        haystacks.append(path.read_text(encoding="utf-8"))
    for tenant in ("gulf_build", "desert_foods", "emirates_tech"):
        assert all(tenant not in text for text in haystacks), tenant
