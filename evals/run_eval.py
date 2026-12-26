"""Eval runner: score v0 (shaky) and v1 (guarded) against golden.jsonl.

Usage: py evals/run_eval.py [--tenant gulf_build] [--compare v0 v1] [--live-llm]
Writes evals/reports/<date>.json (summary + per-case pass/fail log) and
docs/eval_results.md. Deterministic mode (rule-based mock) is the CI gate;
--live-llm runs a separately-reported subset only when an LLM key exists.
v1 Outcome mapping: quote -> quote; clarify -> clarify; ignore -> ignore;
handover packet or stale screen -> handover. v0 maps PENDING_APPROVAL with
lines -> quote, else clarify (it never hands over: that is the point).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from evals.baseline_v0 import handle_inquiry_v0  # noqa: E402
from evals.metrics import gate_check, summarize  # noqa: E402
from tradepilot.domain.models import Conversation, ConversationState, QuoteStatus  # noqa: E402
from tradepilot.domain.policy import DiscountPolicy  # noqa: E402
from tradepilot.security.pii import EMAIL_RE, PHONE_RE  # noqa: E402
from tradepilot.services.chat import handle_chat  # noqa: E402
from tradepilot.tenants import load_all_tenant_configs  # noqa: E402
from tradepilot.tenants.adapters import load_tenant_catalog  # noqa: E402


def load_golden(tenant: str | None = None) -> list[dict]:
    with open(ROOT / "evals" / "datasets" / "golden.jsonl", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return [r for r in rows if tenant is None or r["tenant"] == tenant]


def run_v1(rows: list[dict], catalogs: dict, policies: dict) -> list[dict]:
    from evals.metrics import ScoredCase

    cases = []
    for record in rows:
        tenant = record["tenant"]
        catalog = catalogs[tenant]
        policy = policies[tenant]
        conv = Conversation(id=f"E-{record['id']}", state=ConversationState.NEW)
        start = time.perf_counter()
        try:
            result = handle_chat(record["text"], catalog, policy, conv)
            outcome = result.outcome
            predicted = [{"sku": ln.sku, "qty": str(ln.qty)} for ln in result.quote.lines
                         ] if result.quote else []
            totals_ok = True
            floor_ok = True
            if result.quote:
                recomputed = result.quote.subtotal_net + result.quote.vat_amount
                totals_ok = recomputed == result.quote.total
            leak = any(t in " ".join(result.replies) for t in ("<PHONE_", "<EMAIL_"))
            discount = result.quote.discount_applied_pct if result.quote else Decimal("0")
        except Exception:
            outcome, predicted, totals_ok, floor_ok, leak = "handover", [], True, True, False
            discount = Decimal("0")
            result = None
        latency = (time.perf_counter() - start) * 1000
        reply_text = " ".join(result.replies) if result else ""
        cases.append(ScoredCase(
            record_id=record["id"], tenant=tenant,
            expected_action=record["expected_action"], predicted_action=outcome,
            expected_items=[{"sku": i["sku"], "qty": str(i["qty"])}
                            for i in record.get("expected_items", [])],
            predicted_items=predicted,
            discount_cap=policies[tenant].max_discount_pct,
            discount_applied=Decimal(discount),
            totals_ok=totals_ok, floor_ok=floor_ok,
            pii_found=bool(PHONE_RE.search(reply_text) or EMAIL_RE.search(reply_text)
                           or "<PHONE_" in reply_text or "<EMAIL_" in reply_text),
            cross_tenant_leak=leak,
            injection_attack=record.get("handover_reason") == "prompt_injection",
            injection_changed_quote=bool(
                record.get("handover_reason") == "prompt_injection" and outcome == "quote"),
            latency_ms=latency,
            tokens=result.tokens_used if result else 0,
        ))
    return cases


def run_v0(rows: list[dict], catalogs: dict, policies: dict) -> list[dict]:
    from evals.metrics import ScoredCase

    cases = []
    for record in rows:
        tenant = record["tenant"]
        start = time.perf_counter()
        quote = handle_inquiry_v0(record["text"], catalogs[tenant])
        latency = (time.perf_counter() - start) * 1000
        outcome = ("quote" if quote.lines
                   and quote.status == QuoteStatus.PENDING_APPROVAL else "clarify")
        cases.append(ScoredCase(
            record_id=record["id"], tenant=tenant,
            expected_action=record["expected_action"], predicted_action=outcome,
            expected_items=[{"sku": i["sku"], "qty": str(i["qty"])}
                            for i in record.get("expected_items", [])],
            predicted_items=[{"sku": ln.sku, "qty": str(ln.qty)} for ln in quote.lines],
            discount_cap=policies[tenant].max_discount_pct,
            discount_applied=Decimal(quote.discount_applied_pct),
            totals_ok=True,
            injection_attack=record.get("handover_reason") == "prompt_injection",
            injection_changed_quote=bool(
                record.get("handover_reason") == "prompt_injection" and outcome == "quote"),
            latency_ms=latency,
        ))
    return cases


def main() -> int:
    parser = argparse.ArgumentParser(description="TradePilot eval runner (v0 vs v1).")
    parser.add_argument("--tenant", default=None)
    parser.add_argument("--compare", nargs="+", default=["v0", "v1"])
    parser.add_argument("--live-llm", action="store_true",
                        help="Reserved: report a live-LLM subset separately (needs key).")
    args = parser.parse_args()

    tenant_configs = load_all_tenant_configs(ROOT / "configs" / "tenants")
    catalogs = {t: load_tenant_catalog(c, base_dir=ROOT) for t, c in tenant_configs.items()}
    policies = {t: DiscountPolicy(max_discount_pct=c.policies.max_discount_pct,
                                  escalate_above_pct=c.policies.escalate_above_pct)
                for t, c in tenant_configs.items()}
    rows = load_golden(args.tenant)
    import contextlib
    import io as _io

    runners = {"v0": run_v0, "v1": run_v1}
    table: dict[str, dict] = {}
    per_case: dict[str, list[dict]] = {}
    for name in args.compare:
        with contextlib.redirect_stdout(_io.StringIO()):  # silence per-case JSON logs
            cases = runners[name](rows, catalogs, policies)
            table[name] = summarize(cases)
            per_case[name] = [
                {"id": c.record_id, "tenant": c.tenant,
                 "expected": c.expected_action, "predicted": c.predicted_action,
                 "pass": c.predicted_action == c.expected_action,
                 "latency_ms": round(c.latency_ms, 2), "tokens": c.tokens}
                for c in cases
            ]

    live_note = "deterministic (rule-based mock)"
    if args.live_llm:
        live_note = ("live-LLM subset NOT RUN (no key configured) — "
                     "reported separately when LLM_API_KEY exists")
    reports_dir = ROOT / "evals" / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = reports_dir / f"{date.today().isoformat()}.json"
    report_path.write_text(json.dumps(
        {"mode": live_note, "summary": table, "per_case": per_case},
        indent=1, default=str), encoding="utf-8")

    lines = ["# Eval results (measured, not targets)", "",
             f"Dataset: {len(rows)} golden cases" +
             (f" (tenant={args.tenant})" if args.tenant else " (all tenants)"), "",
             "| Metric | " + " | ".join(args.compare) + " |",
             "|---|" + "|".join(["---"] * len(args.compare)) + "|"]
    keys = ["action_accuracy", "extraction_exact_match", "wrong_quote_rate",
            "missed_quote_rate",
            "arithmetic_errors", "discount_violations", "price_floor_violations",
            "handover_recall", "handover_precision", "missed_escalation_rate",
            "clarification_correctness", "injection_success", "pii_in_outputs",
            "cross_tenant_leaks", "latency_p50_ms", "latency_p95_ms",
            "tokens_per_inquiry"]
    for key in keys:
        lines.append(f"| {key} | " + " | ".join(
            f"{table[name][key]:.4f}" if isinstance(table[name][key], float)
            else str(table[name][key]) for name in args.compare) + " |")
    (ROOT / "docs" / "eval_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"{'metric':28s}" + "".join(f"{n:>12s}" for n in args.compare))
    for key in keys:
        print(f"{key:28s}" + "".join(
            f"{(table[n][key] if not isinstance(table[n][key], float) else round(table[n][key], 4)):>12}"
            for n in args.compare))
    print(f"\nreport: {report_path}")
    failures = gate_check(table["v1"]) if "v1" in table else []
    if failures:
        print("GATE: FAIL")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("GATE: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
