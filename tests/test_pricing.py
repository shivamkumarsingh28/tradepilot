from decimal import Decimal

from tradepilot.domain.models import Product
from tradepilot.domain.pricing import assert_quote_totals, price_line, totals


def cement(**kw):
    base = dict(sku="CEM-50", name="Portland Cement 50kg", unit="bag", unit_price=Decimal("18.50"),
                min_price=Decimal("16.00"), min_order_qty=Decimal("50"), stock_qty=Decimal("5000"))
    base.update(kw)
    return Product(**base)


def test_vat_and_totals_exact():
    line = price_line(cement(), Decimal("500"), Decimal("8"))
    assert line.unit_price == Decimal("17.02")
    assert line.line_net == Decimal("8510.00")
    subtotal, vat, total = totals([line])
    assert (subtotal, vat, total) == (Decimal("8510.00"), Decimal("425.50"), Decimal("8935.50"))


def test_two_line_example_totals_exact():
    # Blueprint Section 8.3: cement 500 @ 18.50 with 8% + rebar 200 @ 31.00.
    cement_line = price_line(cement(), Decimal("500"), Decimal("8"))
    rebar = cement(sku="RBR-12", name="Steel Rebar 12mm", unit="pcs", unit_price=Decimal("31.00"),
                   min_price=Decimal("28.00"), min_order_qty=Decimal("100"), stock_qty=Decimal("2000"))
    rebar_line = price_line(rebar, Decimal("200"), Decimal("8"))
    assert (cement_line.unit_price, cement_line.line_net) == (Decimal("17.02"), Decimal("8510.00"))
    assert (rebar_line.unit_price, rebar_line.line_net) == (Decimal("28.52"), Decimal("5704.00"))
    assert totals([cement_line, rebar_line]) == (Decimal("14214.00"), Decimal("710.70"), Decimal("14924.70"))


def test_price_floor_overrides_discount():
    line = price_line(cement(), Decimal("100"), Decimal("20"))
    assert line.unit_price == Decimal("16.00")
    assert any("floor" in w for w in line.warnings)


def test_stock_and_moq_warnings():
    line = price_line(cement(stock_qty=Decimal("10")), Decimal("20"), Decimal("0"))
    assert len(line.warnings) == 2


def test_rejects_bad_inputs():
    import pytest

    for qty, disc in [(Decimal("0"), Decimal("0")), (Decimal("-1"), Decimal("0")),
                      (Decimal("1"), Decimal("-1")), (Decimal("1"), Decimal("101"))]:
        with pytest.raises(ValueError):
            price_line(cement(), qty, disc)
    for bad in [1.5, True, float("nan"), "abc"]:
        with pytest.raises((TypeError, ValueError)):
            price_line(cement(), bad, Decimal("0"))  # type: ignore[arg-type]


def test_totals_assert_recompute_catches_tampering():
    import pytest

    line = price_line(cement(), Decimal("500"), Decimal("8"))
    subtotal, vat, total = totals([line])
    assert_quote_totals(subtotal, vat, total)
    with pytest.raises(ValueError):
        assert_quote_totals(subtotal, vat, total + Decimal("0.01"))
