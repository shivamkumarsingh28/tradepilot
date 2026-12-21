"""WhatsApp Business Cloud API adapter.

Business-function bot only (quotes, orders): Meta restricts general-purpose
AI chatbots on the Business platform. Outbound messages outside the 24h window
need approved templates; collect opt-in before messaging buyers.
"""
from __future__ import annotations

import hashlib
import hmac


def verify_signature(app_secret: str, body: bytes, signature_header: str) -> bool:
    """Verify X-Hub-Signature-256: 'sha256=<hex>' over the raw body."""
    if not app_secret or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header[len("sha256="):])


def parse_webhook(payload: dict) -> tuple[str | None, str | None]:
    """Extract (sender_id, text) from a WhatsApp webhook payload. Never raises."""
    try:
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for message in value.get("messages", []):
                    if message.get("type") == "text":
                        return message.get("from"), (message.get("text") or {}).get("body")
    except Exception:
        return None, None
    return None, None


def parse_verify(params: dict, verify_token: str) -> str | None:
    """Handle the Meta webhook handshake: return hub.challenge on token match."""
    if params.get("hub.mode") == "subscribe" and params.get("hub.verify_token") == verify_token:
        return params.get("hub.challenge")
    return None
