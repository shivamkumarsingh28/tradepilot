"""Conversation logs are purged after RETENTION_DAYS (default 30)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone


def purge_older_than(messages: list[dict], days: int = 30, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    return [m for m in messages if m["created_at"] >= cutoff]
