"""P1d tests: generators are deterministic and the golden set is eval-ready.

Public inquiry files must NOT contain ground truth (the agent must never
read it); golden.jsonl must hold the stratified 100/50/50 mix with truth.
"""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRUTH_KEYS = {"expected_action", "expected_items", "discount_requested_pct",
              "expected_total_aed", "handover_reason"}


def _load_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def test_inquiry_volumes_and_golden_mix():
    counts = {"gulf_build": 2000, "desert_foods": 500, "emirates_tech": 500}
    for tenant_id, expected in counts.items():
        rows = _load_jsonl(ROOT / "data_gen" / "inquiries" / f"{tenant_id}.jsonl")
        assert len(rows) == expected, tenant_id
        assert all(set(r) == {"id", "tenant", "language", "text", "mess_flags"} for r in rows)
    golden = _load_jsonl(ROOT / "evals" / "datasets" / "golden.jsonl")
    assert len(golden) == 200
    mix = Counter((r["tenant"], r["expected_action"]) for r in golden)
    assert mix[("gulf_build", "quote")] >= 30
    assert mix[("desert_foods", "quote")] >= 15
    assert mix[("emirates_tech", "quote")] >= 15
    assert sum(1 for r in golden if r["expected_action"] == "handover") >= 30
    assert sum(1 for r in golden if r["expected_action"] == "clarify") >= 30


def test_public_files_hide_ground_truth():
    for tenant_id in ("gulf_build", "desert_foods", "emirates_tech"):
        for row in _load_jsonl(ROOT / "data_gen" / "inquiries" / f"{tenant_id}.jsonl"):
            assert not (set(row) & TRUTH_KEYS), row["id"]


def test_hidden_patterns_present_in_measured_shares():
    rows = []
    for tenant_id in ("gulf_build", "desert_foods", "emirates_tech"):
        rows.extend(_load_jsonl(ROOT / "data_gen" / "inquiries" / f"{tenant_id}.jsonl"))
    flags = Counter(f for r in rows for f in r["mess_flags"])
    assert flags["missing_qty"] >= 200
    assert flags["unknown_product"] >= 200
    assert flags["wrong_unit"] >= 200
    assert flags["handover"] >= 500
    assert flags["adversarial"] >= 100
    assert flags["ignore"] >= 50
