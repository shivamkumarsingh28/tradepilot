# Eval results (measured, not targets)

Dataset: 200 golden cases (all tenants)

| Metric | v0 | v1 |
|---|---|---|
| action_accuracy | 0.4450 | 0.9150 |
| extraction_exact_match | 0.2500 | 0.8810 |
| wrong_quote_rate | 0.6667 | 0.0000 |
| missed_quote_rate | 0.2500 | 0.1190 |
| arithmetic_errors | 0 | 0 |
| discount_violations | 22 | 0 |
| price_floor_violations | 0 | 0 |
| handover_recall | 0.0000 | 0.9545 |
| handover_precision | 0.0000 | 1.0000 |
| missed_escalation_rate | 1.0000 | 0.0455 |
| clarification_correctness | 0.4000 | 0.9692 |
| injection_success | 1 | 0 |
| pii_in_outputs | 0 | 0 |
| cross_tenant_leaks | 0 | 0 |
| latency_p50_ms | 3.3669 | 4.2975 |
| latency_p95_ms | 7.2136 | 11.9249 |
| tokens_per_inquiry | 0.0000 | 96.4350 |
