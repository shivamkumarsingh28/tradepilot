from datetime import datetime, timedelta, timezone

from tradepilot.jobs.retention import purge_older_than


def test_purges_logs_older_than_30_days():
    now = datetime(2027, 1, 31, tzinfo=timezone.utc)
    msgs = [
        {"id": 1, "created_at": now - timedelta(days=31)},
        {"id": 2, "created_at": now - timedelta(days=5)},
    ]
    assert [m["id"] for m in purge_older_than(msgs, 30, now)] == [2]
