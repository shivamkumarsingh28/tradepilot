from decimal import Decimal


import pytest

from tradepilot.domain.price_sheets import (
    diff_against_live,
    parse_price_sheet_csv,
    verify_staged,
)
from tradepilot.domain.pricing import money

GOOD = """sku,name,unit,unit_price,min_price,min_order_qty,stock_qty,lead_time_days,aliases
CEM-50,Portland Cement 50kg,bag,18.50,16.00,50,5000,1,cement;opc cement
RBR-12,Steel Rebar 12mm,pcs,31.00,28.00,100,2000,2,rebar;steel bar
"""


def test_valid_sheet_stages_clean():
    sheet = parse_price_sheet_csv(GOOD, "catalog.csv")
    assert sheet.status == "STAGED" and not sheet.errors and not sheet.warnings
    assert len(sheet.products) == 2
    assert sheet.products[0].unit_price == Decimal("18.50")
    assert sheet.products[0].min_order_qty == Decimal("50")


def test_bad_rows_reject_whole_sheet():
    text = ("sku,name,unit,unit_price\n"
            "CEM-50,Portland Cement 50kg,bag,18.50\n"
            "CEM-50,Duplicate,bag,19.00\n"
            ",No Sku,bag,10.00\n"
            "NEG-1,Negative,pcs,-5.00\n"
            "FLOOR-1,Bad Floor,pcs,10.00\n")
    # min_price > unit_price check needs the optional column present:
    text = text.replace("sku,name,unit,unit_price\n",
                        "sku,name,unit,unit_price,min_price\n").replace(
        "FLOOR-1,Bad Floor,pcs,10.00\n", "FLOOR-1,Bad Floor,pcs,10.00,12.00\n")
    sheet = parse_price_sheet_csv(text, "bad.csv")
    assert sheet.status == "REJECTED"
    assert sheet.products == []
    assert len(sheet.errors) == 4  # duplicate, missing sku, negative price, floor above price


def test_rejects_float_precision_and_missing_columns():
    sheet = parse_price_sheet_csv("sku,name,unit\nA,B,bag\n", "cols.csv")
    assert sheet.status == "REJECTED"  # missing unit_price
    sheet = parse_price_sheet_csv(
        "sku,name,unit,unit_price\nA,B,bag,18.555\n", "prec.csv")
    assert sheet.status == "REJECTED"  # more than 2 decimals


def test_price_swing_needs_acknowledgement():
    live = parse_price_sheet_csv(GOOD, "live.csv").products
    hiked = GOOD.replace("18.50", "27.75")  # +50%
    staged = parse_price_sheet_csv(hiked, "hiked.csv")
    assert staged.status == "STAGED"
    with pytest.raises(ValueError, match="price-change:CEM-50"):
        verify_staged(staged, live, acknowledged=())
    released = verify_staged(staged, live, acknowledged={"price-change:CEM-50"})
    assert released[0].unit_price == Decimal("27.75")


def test_added_and_removed_skus_need_acknowledgement():
    live = parse_price_sheet_csv(GOOD, "live.csv").products
    text = ("sku,name,unit,unit_price\n"
            "CEM-50,Portland Cement 50kg,bag,18.50\n"
            "NEW-1,New Item,pcs,5.00\n")
    staged = parse_price_sheet_csv(text, "delta.csv")
    warnings = diff_against_live(staged.products, live)
    assert {w.key for w in warnings} == {"new-sku:NEW-1", "removed-sku:RBR-12"}
    with pytest.raises(ValueError, match="new-sku:NEW-1"):
        verify_staged(staged, live, acknowledged={"removed-sku:RBR-12"})
    released = verify_staged(staged, live, acknowledged={"new-sku:NEW-1", "removed-sku:RBR-12"})
    assert {p.sku for p in released} == {"CEM-50", "NEW-1"}


def test_all_money_stays_two_places():
    for p in parse_price_sheet_csv(GOOD, "live.csv").products:
        assert p.unit_price == money(p.unit_price)
        if p.min_price is not None:
            assert p.min_price == money(p.min_price)
