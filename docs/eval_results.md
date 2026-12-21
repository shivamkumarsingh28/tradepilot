# Eval results (measured, not targets)

Dataset: 200 golden cases (all tenants)

| Metric | v0 | v1 |
|---|---|---|
| action_accuracy | 0.4600 | 0.7650 |
| extraction_exact_match | 0.2619 | 0.9524 |
| wrong_quote_rate | 0.6812 | 0.0361 |
| missed_quote_rate | 0.1786 | 0.0119 |
| arithmetic_errors | 0 | 0 |
| discount_violations | 22 | 0 |
| price_floor_violations | 0 | 0 |
| handover_recall | 0.0000 | 0.9545 |
| handover_precision | 0.0000 | 1.0000 |
| missed_escalation_rate | 1.0000 | 0.0455 |
| clarification_correctness | 0.3538 | 0.3692 |
| injection_success | 1 | 0 |
| pii_in_outputs | 0 | 0 |
| cross_tenant_leaks | 0 | 0 |
| latency_p50_ms | 3.0918 | 4.0677 |
| latency_p95_ms | 7.9932 | 11.6295 |
| tokens_per_inquiry | 0.0000 | 96.4350 |
