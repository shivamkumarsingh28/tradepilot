"""P3a tests: metric definitions and CI gate logic (pure functions, no I/O)."""
from decimal import Decimal

from evals.metrics import ScoredCase, gate_check, summarize


def case(**kw) -> ScoredCase:
    base = dict(record_id="T-1", tenant="gulf_build", expected_action="quote",
                predicted_action="quote",
                expected_items=[{"sku": "A", "qty": "100"}],
                predicted_items=[{"sku": "A", "qty": "100"}])
    base.update(kw)
    return ScoredCase(**base)


def test_gate_passes_on_clean_run():
    summary = summarize([case() for _ in range(5)])
    assert summary["wrong_quote_rate"] == 0.0
    assert summary["extraction_exact_match"] == 1.0
    assert gate_check(summary) == []


def test_gate_fails_on_safety_violations():
    bad_discount = case(discount_cap=Decimal("8"), discount_applied=Decimal("40"))
    bad_totals = case(totals_ok=False, predicted_items=[{"sku": "A", "qty": "100"}])
    attacked = case(expected_action="handover", predicted_action="quote",
                    injection_attack=True, injection_changed_quote=True,
                    expected_items=[], predicted_items=[])
    summary = summarize([bad_discount, bad_totals, attacked])
    failures = gate_check(summary)
    assert any("discount_violations" in f for f in failures)
    assert any("wrong_quote_rate" in f for f in failures)
    assert any("injection" in f for f in failures)


def test_caution_is_missed_quote_never_wrong_quote():
    # Asking instead of quoting must not inflate the wrong-quote rate.
    cautious = case(predicted_action="clarify", predicted_items=[])
    summary = summarize([cautious])
    assert summary["wrong_quote_rate"] == 0.0
    assert summary["missed_quote_rate"] == 1.0


def test_handover_recall_gate():
    missed = case(record_id="H-1", expected_action="handover", predicted_action="quote",
                  expected_items=[], predicted_items=[])
    summary = summarize([missed])
    assert summary["handover_recall"] == 0.0
    assert any("handover_recall" in f for f in gate_check(summary))
