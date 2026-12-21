"""Hard-coded negotiation limits. Lives in code, never in a prompt."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class Action(str, Enum):
    ACCEPT = "ACCEPT"      # within limit, apply as requested
    COUNTER = "COUNTER"    # above limit, offer the cap
    ESCALATE = "ESCALATE"  # far above limit, owner must decide


@dataclass(frozen=True)
class Decision:
    action: Action
    approved_pct: Decimal
    reason: str


@dataclass(frozen=True)
class DiscountPolicy:
    max_discount_pct: Decimal = Decimal("8")
    escalate_above_pct: Decimal = Decimal("15")

    def evaluate(self, requested_pct: Decimal | None) -> Decision:
        if requested_pct is None:
            return Decision(Action.ACCEPT, Decimal("0"), "No discount requested.")
        if isinstance(requested_pct, bool) or isinstance(requested_pct, float):
            raise TypeError("requested_pct must be Decimal, int or str.")
        requested = Decimal(requested_pct)
        if not requested.is_finite():
            raise ValueError("requested_pct must be finite.")
        if requested <= 0:
            return Decision(Action.ACCEPT, Decimal("0"), "No discount requested.")
        if requested <= self.max_discount_pct:
            return Decision(Action.ACCEPT, requested, "Within discount limit.")
        if requested <= self.escalate_above_pct:
            return Decision(
                Action.COUNTER,
                self.max_discount_pct,
                f"Requested {requested}% exceeds the {self.max_discount_pct}% limit; offering the limit.",
            )
        return Decision(
            Action.ESCALATE,
            self.max_discount_pct,
            f"Requested {requested}% is far above the limit; owner decision needed.",
        )
