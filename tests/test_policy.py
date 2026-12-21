from decimal import Decimal

from tradepilot.domain.policy import Action, DiscountPolicy

P = DiscountPolicy(max_discount_pct=Decimal("8"))


def test_within_limit_accepts():
    d = P.evaluate(Decimal("5"))
    assert d.action == Action.ACCEPT and d.approved_pct == Decimal("5")


def test_above_limit_counters_at_cap():
    d = P.evaluate(Decimal("12"))
    assert d.action == Action.COUNTER and d.approved_pct == Decimal("8")


def test_far_above_limit_escalates_but_never_exceeds_cap():
    d = P.evaluate(Decimal("30"))
    assert d.action == Action.ESCALATE and d.approved_pct == Decimal("8")


def test_none_means_no_discount():
    assert P.evaluate(None).approved_pct == Decimal("0")


def test_never_exceeds_cap_or_floor_limits():
    import pytest

    for asked in ["0", "-5", "8", "8.0001", "15", "15.0001", "40", "100"]:
        d = P.evaluate(Decimal(asked))
        assert d.approved_pct <= P.max_discount_pct
    with pytest.raises((TypeError, ValueError)):
        P.evaluate(1.5)  # type: ignore[arg-type]
