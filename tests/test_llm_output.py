"""P2b tests: every LLM-output validation layer L1-L5 (Mock LLM only, no network)."""
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from tradepilot.domain.catalog import load_catalog
from tradepilot.guardrails.llm_output import (
    evidence_check,
    grounding_check,
    parse_strict,
    plausibility_check,
    shadow_compare,
    validate_extraction,
)

ROOT = Path(__file__).resolve().parents[1]
CATALOG = load_catalog(ROOT / "data" / "sample" / "catalog.csv")
TEXT = "need 100 bags cement, 10% discount"


def good_payload() -> dict:
    return {
        "intent": "new_request",
        "accepts": False,
        "items": [{"raw_text": "cement", "qty": 100, "unit": "bags"}],
        "discount_request_pct": 10,
        "delivery_note": None,
    }


def test_l1_strict_schema_rejects_extras_and_repairs_once():
    with pytest.raises(ValidationError):
        parse_strict({**good_payload(), "unit_price": 18.50})  # LLM must never emit prices
    with pytest.raises(ValidationError):
        parse_strict({**good_payload(), "items": [{"raw_text": "x", "qty": 1}] * 21})
    report = validate_extraction({"bad": "shape"}, TEXT, CATALOG, repair_payload=good_payload())
    assert "L1" in report.passed and not report.fallback_used
    fallback = validate_extraction({"bad": "shape"}, TEXT, CATALOG,
                                   repair_payload={"still": "bad"})
    assert fallback.fallback_used and fallback.inquiry.items


def test_l2_drops_unevidenced_qty_and_discount():
    inquiry, _ = evidence_check(parse_strict(good_payload()), TEXT)
    assert len(inquiry.items) == 1  # 100 and 10% both present
    hallucinated = dict(good_payload())
    hallucinated["items"] = [{"raw_text": "cement", "qty": 9999, "unit": "bags"}]
    hallucinated["discount_request_pct"] = 77
    kept, dropped = evidence_check(parse_strict(hallucinated), TEXT)
    assert dropped == 2 and not kept.items and kept.discount_request_pct is None


def test_l2_normalizes_arabic_indic_digits():
    inquiry, _ = evidence_check(parse_strict(good_payload()), "need ١٠٠ bags cement, ١٠% off")
    assert len(inquiry.items) == 1 and inquiry.discount_request_pct == 10


def test_l3_plausibility_ranges():
    bad = parse_strict(good_payload())
    bad.items[0].qty = Decimal("-5")
    bad.discount_request_pct = Decimal("150")
    problems = plausibility_check(bad)
    assert any("qty" in p for p in problems) and any("discount" in p for p in problems)


def test_l4_ungrounded_product_does_not_price():
    payload = dict(good_payload())
    payload["items"] = [{"raw_text": "unobtainium rods", "qty": 5, "unit": "pcs"}]
    kept, unknown = grounding_check(parse_strict(payload), CATALOG)
    assert not kept.items and unknown == ["unobtainium rods"]
    report = validate_extraction(payload, "need 5 unobtainium rods", CATALOG)
    assert "L4" not in report.passed  # must become ASK, never a quote line


def test_l5_shadow_disagreement_lowers_confidence():
    assert shadow_compare(parse_strict(good_payload()), TEXT) is False
    # Same numbers, different split: LLM merges two lines into one item.
    merged = dict(good_payload())
    merged["items"] = [{"raw_text": "cement", "qty": 100, "unit": "bags"}]
    text = "need 100 bags cement and 50 bags sand, 10% off"
    assert shadow_compare(parse_strict(merged), text) is True
    report = validate_extraction(merged, text, CATALOG)
    assert report.disagreement and report.confidence_penalty >= Decimal("0.15")
