"""Follow-ups + order record + approval validity (P2 leftovers)."""
from pathlib import Path

from tradepilot.agents.pipeline import approve, handle_inquiry
from tradepilot.demo.followups import DemoStore
from tradepilot.domain.catalog import load_catalog
from tradepilot.domain.models import QuoteStatus

CATALOG = load_catalog(Path(__file__).resolve().parents[1] / "data" / "sample" / "catalog.csv")


def test_approve_marks_validity_and_schedules_followups():
    q = handle_inquiry("100 bags cement", CATALOG)
    approve(q, valid_days=7)
    assert q.status == QuoteStatus.APPROVED
    assert any("valid for 7 days" in n for n in q.notes)
    store = DemoStore()
    assert [f.due_in_days for f in store.schedule_follow_ups(q.id)] == [1, 3]


def test_accept_creates_order_record():
    store = DemoStore()
    order = store.accept_quote("Q-ABC")
    assert order.status == "OPEN" and order.quote_id == "Q-ABC"
