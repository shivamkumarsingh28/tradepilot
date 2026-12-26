"""Escalation packet: the ONE handover schema (plan item F16)."""
from __future__ import annotations

from pydantic import BaseModel


class EscalationPacket(BaseModel):
    reason: str
    priority: str = "normal"  # urgent | high | normal
    buyer_message_masked: str = ""
    language: str = "en"
    quote_id: str | None = None
    suggested_next_step: str = ""
