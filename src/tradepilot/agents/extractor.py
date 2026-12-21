"""Turns a masked buyer message into a structured inquiry.

RuleBasedExtractor works offline (tests, demo). LLMExtractor is the planned
model-backed version: same output schema, masked text in, JSON out, no prices.
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Protocol

from ..domain.models import ExtractedInquiry, ExtractedItem

UNITS = {"bag", "bags", "pcs", "pc", "piece", "pieces", "kg", "ton", "tons", "tonnes", "box", "boxes", "bucket", "buckets", "carton", "cartons", "roll", "rolls"}
ITEM_RE = re.compile(r"(?P<qty>\d+(?:\.\d+)?)\s*(?P<rest>[^,;\n]+)")
DISC_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
STOP = re.compile(r"\b(please|pls|need|price for|looking for|can you|by|call|mail|email|discount|hi|hello|do|"
                  r"chahiye|chaahiye|चाहिए|चाहिये|چھاہیے|چاہیے|أحتاج|احتاگ|بھائی|بھائى|بھائی|भाई|bhai)\b.*$", re.I | re.S)


class Extractor(Protocol):
    def extract(self, masked_text: str) -> ExtractedInquiry: ...


class RuleBasedExtractor:
    def extract(self, masked_text: str) -> ExtractedInquiry:
        disc = DISC_RE.search(masked_text)
        text = DISC_RE.sub(" ", masked_text)
        text = re.sub(r"<[A-Z]+_\d+>", " ", text)
        items: list[ExtractedItem] = []
        for seg in re.split(r",|;|\n|\.\s|\band\b", text, flags=re.I):
            m = ITEM_RE.search(seg)
            if not m:
                continue
            words = m.group("rest").strip().split()
            unit = None
            if words and words[0].lower() in UNITS:
                unit = words.pop(0).lower()
            if words and words[0].lower() == "of":
                words.pop(0)
            name = STOP.sub("", " ".join(words)).strip(" .")
            if name:
                items.append(ExtractedItem(raw_text=name, qty=Decimal(m.group("qty")), unit=unit))
        return ExtractedInquiry(
            items=items,
            discount_request_pct=Decimal(disc.group(1)) if disc else None,
        )


class LLMExtractor:
    """Planned: call a model with masked text and a strict JSON schema (ExtractedInquiry)."""

    def extract(self, masked_text: str) -> ExtractedInquiry:  # pragma: no cover
        raise NotImplementedError("Set LLM_PROVIDER and implement the provider call here.")
