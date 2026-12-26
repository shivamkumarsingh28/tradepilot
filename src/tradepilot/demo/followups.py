"""Follow-ups + minimal orders (plan items F11, F12). In-memory, demo-grade."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FollowUp:
    quote_id: str
    due_in_days: int
    channel: str = "web"
    done: bool = False


@dataclass
class OrderRecord:
    order_id: str
    quote_id: str
    status: str = "OPEN"  # status only; tracking/payment are post-submission


@dataclass
class DemoStore:
    follow_ups: list[FollowUp] = field(default_factory=list)
    orders: dict[str, OrderRecord] = field(default_factory=dict)

    def schedule_follow_ups(self, quote_id: str) -> list[FollowUp]:
        """F11: +1 day and +3 day reminders on approval (advance-time demo)."""
        self.follow_ups.extend([FollowUp(quote_id, 1), FollowUp(quote_id, 3)])
        return self.follow_ups[-2:]

    def accept_quote(self, quote_id: str) -> OrderRecord:
        """F12: buyer 'yes' on a live quote becomes an ACCEPTED order record."""
        order = OrderRecord(order_id=f"O-{quote_id}", quote_id=quote_id)
        self.orders[order.order_id] = order
        return order
