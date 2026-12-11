"""Mask contact details BEFORE any text reaches a model."""
from __future__ import annotations

import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w])(?:\+?\d{1,3}[\s\-]?)?(?:\(?\d{2,3}\)?[\s\-]?)\d{3}[\s\-]?\d{3,4}(?![\w])")


def mask_text(text: str) -> tuple[str, dict[str, str]]:
    """Return (masked_text, vault). The vault maps tokens back to originals and stays server-side."""
    vault: dict[str, str] = {}

    def _sub(pattern: re.Pattern[str], label: str, s: str) -> str:
        def repl(m: re.Match[str]) -> str:
            token = f"<{label}_{len([k for k in vault if k.startswith('<' + label)]) + 1}>"
            vault[token] = m.group(0)
            return token

        return pattern.sub(repl, s)

    masked = _sub(EMAIL_RE, "EMAIL", text)
    masked = _sub(PHONE_RE, "PHONE", masked)
    return masked, vault


def unmask_text(text: str, vault: dict[str, str]) -> str:
    for token, original in vault.items():
        text = text.replace(token, original)
    return text
