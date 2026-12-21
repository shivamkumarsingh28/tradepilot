"""Structured JSON logs + tracing + cost tracking (blueprint Sections 13-14).

append_log() writes one JSON line per event with request_id + tenant_id.
CostTracker accumulates llm_calls-shaped records and enforces the daily
per-tenant budget: over budget -> rules-only mode (no model calls).
Metrics holds the counters behind GET /v1/metrics.
"""
from __future__ import annotations

import json
import sys
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


def new_request_id() -> str:
    return f"req-{uuid.uuid4().hex[:12]}"


def append_log(event: str, request_id: str = "", tenant_id: str = "",
               stream=None, **fields: object) -> dict:
    """Write one structured log line. Returns the record (testable, no I/O lock-in)."""
    record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "event": event, "request_id": request_id, "tenant_id": tenant_id,
              **fields}
    print(json.dumps(record, default=str), file=stream or sys.stdout, flush=True)
    return record


@dataclass
class LLMCallRecord:
    tenant: str
    conversation_id: str
    node: str
    provider: str
    model: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: float
    ok: bool


@dataclass
class CostTracker:
    daily_budget_usd: float = 5.0
    calls: list[LLMCallRecord] = field(default_factory=list)

    def record(self, call: LLMCallRecord) -> None:
        self.calls.append(call)

    def day_cost(self, tenant: str, day: str | None = None) -> float:
        _ = day  # per-process tracker: all calls are "today"; day kept for schema parity
        return sum(c.cost_usd for c in self.calls if c.tenant == tenant)

    def over_budget(self, tenant: str) -> bool:
        return self.day_cost(tenant) > self.daily_budget_usd

    def rules_only_mode(self, tenant: str) -> bool:
        """Over budget -> skip model calls, run the rule extractor directly."""
        return self.over_budget(tenant)


@dataclass
class Metrics:
    conversations: int = 0
    quotes_built: int = 0
    handovers: int = 0
    clarifications: int = 0
    tokens_total: int = 0
    cost_total_usd: float = 0.0
    latencies_ms: list[float] = field(default_factory=list)

    def observe_chat(self, outcome: str, tokens: int, cost_usd: float, latency_ms: float) -> None:
        self.conversations += 1
        self.tokens_total += tokens
        self.cost_total_usd += cost_usd
        self.latencies_ms.append(latency_ms)
        if outcome == "quote":
            self.quotes_built += 1
        elif outcome == "handover":
            self.handovers += 1
        elif outcome == "clarify":
            self.clarifications += 1

    def summary(self) -> dict:
        lat = sorted(self.latencies_ms)
        return {
            "conversations": self.conversations,
            "quotes_built": self.quotes_built,
            "handovers": self.handovers,
            "clarifications": self.clarifications,
            "tokens_total": self.tokens_total,
            "cost_total_usd": round(self.cost_total_usd, 6),
            "cost_per_conversation_usd": round(self.cost_total_usd / self.conversations, 6)
            if self.conversations else 0.0,
            "latency_p50_ms": round(lat[len(lat) // 2], 2) if lat else 0.0,
            "latency_p95_ms": round(lat[min(len(lat) - 1, int(len(lat) * 0.95))], 2) if lat else 0.0,
            "today": date.today().isoformat(),
        }


@dataclass
class CircuitBreaker:
    """After N consecutive LLM failures, skip the model for cooldown_s (Section 15)."""
    failures_to_open: int = 3
    cooldown_s: float = 60.0
    consecutive_failures: int = 0
    opened_at: float = 0.0

    def record_success(self) -> None:
        self.consecutive_failures = 0
        self.opened_at = 0.0

    def record_failure(self) -> None:
        self.consecutive_failures += 1
        if self.consecutive_failures >= self.failures_to_open:
            self.opened_at = time.monotonic()

    @property
    def is_open(self) -> bool:
        if not self.opened_at:
            return False
        if time.monotonic() - self.opened_at >= self.cooldown_s:
            self.consecutive_failures = 0
            self.opened_at = 0.0
            return False
        return True

    def allow_model(self) -> bool:
        return not self.is_open


def retry_delay_s(attempt: int, base: float = 0.5) -> float:
    """Exponential backoff: 0.5s, 1s, 2s (Section 15). No sleep here; caller sleeps."""
    return base * (2 ** max(0, attempt))


METRICS_BY_TENANT: dict[str, Metrics] = defaultdict(Metrics)
TRACKER = CostTracker()
BREAKER = CircuitBreaker()


def get_metrics(tenant: str) -> Metrics:
    return METRICS_BY_TENANT[tenant]


def _decimal_default(value: object) -> object:
    return str(value) if isinstance(value, Decimal) else str(value)
