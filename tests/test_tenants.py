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
    by_sku = {p.sku: p for p in products}
    assert by_sku["GB-CEM50"].unit == "bag"  # BAG -> bag via unit_map
    assert by_sku["GB-CEM50"].unit_price == Decimal("18.50")  # already AED
    assert "cement" in by_sku["GB-CEM50"].aliases


def test_nested_json_with_dotted_paths_and_fx():
    config = load_tenant_config(ROOT / "configs" / "tenants" / "desert_foods.yaml")
    products = load_tenant_catalog(config, base_dir=ROOT)
    by_sku = {p.sku: p for p in products}
    rice = by_sku["DF-RICE25"]
    assert rice.unit == "bag" and rice.min_order_qty == Decimal("20")
    assert rice.unit_price == (Decimal("28.5") * Decimal("3.6725")).quantize(Decimal("0.01"))
    assert rice.min_price == (Decimal("26.0") * Decimal("3.6725")).quantize(Decimal("0.01"))
    assert "basmati" in rice.aliases


def test_semicolon_decimal_comma_with_fx():
    config = load_tenant_config(ROOT / "configs" / "tenants" / "emirates_tech.yaml")
    products = load_tenant_catalog(config, base_dir=ROOT)
    by_sku = {p.sku: p for p in products}
    laptop = by_sku["ET-LAP14"]
    assert laptop.unit == "pcs"  # STK -> pcs via unit_map
    assert laptop.unit_price == (Decimal("1299.00") * Decimal("3.6725")).quantize(Decimal("0.01"))
    assert any("lap" in a.lower() for a in [laptop.name, *laptop.aliases])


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
