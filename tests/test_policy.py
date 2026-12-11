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
