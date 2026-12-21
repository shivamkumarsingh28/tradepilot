"""i18n: language detect, digit normalisation, buyer templates en/ar/hi/ur.

Detection is script-based (Devanagari -> hi; Urdu-only letters -> ur;
Arabic block -> ar; else roman -> en/Hinglish by wordlist). Digits in all
three non-Latin scripts fold to ASCII before any number is read. Templates
carry only code-computed numbers; a native-speaker review is still owed.
"""
from __future__ import annotations

import re

from ..guardrails.llm_output import normalize_digits  # reuse: ar/ur/deva -> ASCII

__all__ = ["detect_language", "normalize_digits", "render_template", "TEMPLATES"]

ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
DEVA_RE = re.compile(r"[\u0900-\u097F]")
URDU_ONLY = set("ٹڈڑھکگےھہۂءؤئۃۓے")
HINGLISH_WORDS = {
    "bhai", "chahiye", "bori", "rate", "batao", "kitna", "kya", "mujhe",
    "paisa", "saman", "maal", "do", "ka", "ki", "ke", "mein", "hai",
}

TEMPLATES: dict[str, dict[str, str]] = {
    "ack_quote": {
        # {total} is filled by code from the priced quote. Never by the LLM.
        "en": "Thanks, we have your request. Your quotation total is AED {total}. We will send it shortly.",
        "ar": "شكرا، استلمنا طلبك. إجمالي عرض السعر {total} درهم. سنرسله قريبا.",
        "hi": "धन्यवाद, आपका अनुरोध मिल गया। कोटेशन कुल AED {total} है। हम जल्द भेजेंगे।",
        "ur": "شکریہ، آپ کی درخواست مل گئی۔ کوٹیشن کی کل رقم {total} درہم ہے۔ ہم جلد بھیجیں گے۔",
    },
    "ask_clarify": {
        "en": "Could you please confirm: {question}",
        "ar": "هل يمكنك التأكيد: {question}",
        "hi": "कृपया पुष्टि करें: {question}",
        "ur": "براہ کرم تصدیق کریں: {question}",
    },
    "handover": {
        "en": "Thanks, our team will reply to you shortly.",
        "ar": "شكرا، سيرد عليك فريقنا قريبا.",
        "hi": "धन्यवाद, हमारी टीम जल्द जवाब देगी।",
        "ur": "شکریہ، ہماری ٹیم جلد جواب دے گی۔",
    },
}


def detect_language(text: str) -> str:
    """Return en | hinglish | ar | hi | ur. Short 'ok' stays with prior context (en default)."""
    if DEVA_RE.search(text):
        return "hi"
    if ARABIC_RE.search(text):
        letters = set(text)
        if letters & URDU_ONLY:
            return "ur"
        return "ar"
    words = set(re.findall(r"[a-zA-Z]+", text.lower()))
    if words & HINGLISH_WORDS:
        return "hinglish"
    return "en"


def render_template(key: str, language: str, **kwargs: object) -> str:
    """Render a buyer template. Unknown key/language falls back to English."""
    lang = language if language in ("en", "ar", "hi", "ur", "hinglish") else "en"
    table = TEMPLATES.get(key, TEMPLATES["handover"])
    template = table.get(lang if lang != "hinglish" else "en", table["en"])
    return template.format(**kwargs)
