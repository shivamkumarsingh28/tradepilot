from decimal import Decimal

from tradepilot.domain.models import Product
from tradepilot.domain.pricing import price_line, totals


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


def test_price_floor_overrides_discount():
    line = price_line(cement(), Decimal("100"), Decimal("20"))
    assert line.unit_price == Decimal("16.00")
    assert any("floor" in w for w in line.warnings)


def test_stock_and_moq_warnings():
    line = price_line(cement(stock_qty=Decimal("10")), Decimal("20"), Decimal("0"))
    assert len(line.warnings) == 2
