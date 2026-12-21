"""Telegram is the easiest live channel for demos (no business verification)."""
from __future__ import annotations

import httpx


def parse_update(update: dict) -> tuple[str | None, str | None]:
    msg = update.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    return (str(chat_id) if chat_id is not None else None), msg.get("text")


def send_message(token: str, chat_id: str, text: str) -> None:  # pragma: no cover
    httpx.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": text}, timeout=10)
