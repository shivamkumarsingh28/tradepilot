"""L1-L5 LLM-output validation (blueprint Section 11).

L1 schema (strict Pydantic, extra=forbid, items<=20) -> repair prompt once,
  then rule-based fallback.
L2 evidence: every qty digit and discount% must appear in the masked text
  (digit-normalised); every raw_text must fuzzy-match the text; drops + penalty.
L3 plausibility: 0 < qty <= MAX_QTY, 0 <= discount <= 100, known unit words.
L4 catalog grounding: raw_text must match the catalog (code matcher only).
L5 shadow compare: rule-based extractor runs alongside; disagreement lowers
  confidence and is logged as disagreement_rate.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from difflib import SequenceMatcher

from ..agents.extractor import ExtractedInquiry, RuleBasedExtractor
from ..domain.catalog import match_product
from ..domain.models import Product

NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")

MAX_QTY = Decimal("1000000")
MAX_ITEMS = 20
KNOWN_UNITS = {
    "bag", "bags", "pcs", "pc", "piece", "pieces", "kg", "ton", "tons", "tonne",
    "tonnes", "box", "boxes", "bucket", "buckets", "carton", "cartons",
    "roll", "rolls", "l", "ltr", "litre", "liter", "m", "meter", "metre",
}
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
UR_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
DEVA_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


@dataclass
class ValidationReport:
    inquiry: ExtractedInquiry
    passed: list[str] = field(default_factory=list)  # e.g. ["L1", "L2", ...]
    dropped_items: int = 0
    confidence_penalty: Decimal = Decimal("0")
    disagreement: bool = False  # L5: rule-based shadow disagrees
    fallback_used: bool = False  # L1 repair failed -> rules produced this inquiry
    notes: list[str] = field(default_factory=list)


def normalize_digits(text: str) -> str:
    return text.translate(AR_DIGITS).translate(UR_DIGITS).translate(DEVA_DIGITS)


def parse_strict(payload: dict) -> ExtractedInquiry:
    """L1: strict schema. Raises ValidationError on extra keys, bad types, >20 items."""
    return ExtractedInquiry.model_validate(payload)


def _fuzzy_contains(haystack: str, needle: str, threshold: float = 0.8) -> bool:
    needle = " ".join(needle.lower().split())
    haystack = " ".join(haystack.lower().split())
    if not needle:
        return False
    if needle in haystack:
        return True
    words = needle.split()
    window = len(words)
    hay_words = haystack.split()
    for i in range(max(1, len(hay_words) - window + 2)):
        chunk = " ".join(hay_words[i:i + window])
        if SequenceMatcher(None, needle, chunk).ratio() >= threshold:
            return True
    return False


def evidence_check(inquiry: ExtractedInquiry, masked_text: str) -> tuple[ExtractedInquiry, int]:
    """L2: drop items/qtys/discounts with no evidence in the message. Returns (kept, dropped)."""
    text = normalize_digits(masked_text)
    numbers = set(NUMBER_RE.findall(text))
    kept_items = []
    dropped = 0
    for item in inquiry.items:
        if item.qty is not None and normalize_digits(str(item.qty)) not in numbers:
            dropped += 1
            continue
        if not _fuzzy_contains(text, item.raw_text):
            dropped += 1
            continue
        kept_items.append(item)
    discount = inquiry.discount_request_pct
    if discount is not None and normalize_digits(str(discount)) not in numbers:
        discount = None
        dropped += 1
    return inquiry.model_copy(update={"items": kept_items, "discount_request_pct": discount}), dropped


def plausibility_check(inquiry: ExtractedInquiry) -> list[str]:
    """L3: returns a list of problems (empty = plausible)."""
    problems = []
    if len(inquiry.items) > MAX_ITEMS:
        problems.append(f"too many items: {len(inquiry.items)} > {MAX_ITEMS}")
    for item in inquiry.items:
        if item.qty is not None and not (Decimal("0") < Decimal(item.qty) <= MAX_QTY):
            problems.append(f"qty out of range: {item.qty}")
        if item.unit is not None and item.unit.lower() not in KNOWN_UNITS:
            problems.append(f"unknown unit: {item.unit}")
    if inquiry.discount_request_pct is not None and not (
        Decimal("0") <= Decimal(inquiry.discount_request_pct) <= Decimal("100")
    ):
        problems.append(f"discount out of range: {inquiry.discount_request_pct}")
    return problems


def grounding_check(
    inquiry: ExtractedInquiry, catalog: list[Product]
) -> tuple[ExtractedInquiry, list[str]]:
    """L4: keep only items the code matcher grounds in the catalog."""
    kept, unknown = [], []
    for item in inquiry.items:
        if match_product(item.raw_text, catalog) is None:
            unknown.append(item.raw_text)
        else:
            kept.append(item)
    return inquiry.model_copy(update={"items": kept}), unknown


def shadow_compare(llm: ExtractedInquiry, masked_text: str) -> bool:
    """L5: True when the rule-based shadow extractor disagrees on qty/items."""
    shadow = RuleBasedExtractor().extract(masked_text)
    llm_key = sorted((i.raw_text.lower().strip(), str(i.qty)) for i in llm.items)
    shadow_key = sorted((i.raw_text.lower().strip(), str(i.qty)) for i in shadow.items)
    llm_disc = llm.discount_request_pct
    shadow_disc = shadow.discount_request_pct
    if llm_disc is not None and shadow_disc is not None and Decimal(llm_disc) != Decimal(shadow_disc):
        return True
    return llm_key != shadow_key


def validate_extraction(
    payload: dict,
    masked_text: str,
    catalog: list[Product],
    repair_payload: dict | None = None,
) -> ValidationReport:
    """Run L1-L5. One repair attempt allowed (pass the repaired payload); else rules fallback."""
    try:
        inquiry = parse_strict(payload)
        repaired = False
    except Exception:
        if repair_payload is None:
            raise
        try:
            inquiry = parse_strict(repair_payload)
            repaired = True
        except Exception:
            fallback = RuleBasedExtractor().extract(masked_text)
            return ValidationReport(
                inquiry=fallback, passed=[], fallback_used=True,
                confidence_penalty=Decimal("0.4"),
                notes=["L1 failed twice; rule-based fallback used."],
            )
    report = ValidationReport(inquiry=inquiry, passed=["L1"])
    if repaired:
        report.notes.append("L1 passed after one repair prompt.")
    inquiry, dropped = evidence_check(inquiry, masked_text)
    report.dropped_items = dropped
    if dropped:
        report.confidence_penalty += Decimal("0.1") * dropped
        report.notes.append(f"L2 dropped {dropped} unevidenced value(s).")
    else:
        report.passed.append("L2")
    problems = plausibility_check(inquiry)
    if problems:
        report.confidence_penalty += Decimal("0.2")
        report.notes.extend(f"L3: {p}." for p in problems)
    else:
        report.passed.append("L3")
    inquiry, unknown = grounding_check(inquiry, catalog)
    if unknown:
        report.confidence_penalty += Decimal("0.1") * len(unknown)
        report.notes.append(f"L4 ungrounded (ask buyer): {unknown}.")
    else:
        report.passed.append("L4")
    report.disagreement = shadow_compare(inquiry, masked_text)
    if report.disagreement:
        report.confidence_penalty += Decimal("0.15")
        report.notes.append("L5 shadow extractor disagrees; confidence lowered.")
    else:
        report.passed.append("L5")
    report.inquiry = inquiry
    if report.confidence_penalty > 1:
        report.confidence_penalty = Decimal("1")
    return report
