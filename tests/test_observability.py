"""P3b + P3d tests: observability primitives, unit-mismatch clarify, metrics API."""
import io
import time
from pathlib import Path

from fastapi.testclient import TestClient

from tradepilot.api.main import app
from tradepilot.domain.catalog import load_catalog
from tradepilot.domain.models import Conversation, ConversationState, QuoteStatus
from tradepilot.domain.policy import DiscountPolicy
from tradepilot.observability import (
    CircuitBreaker,
    CostTracker,
    LLMCallRecord,
    append_log,
    retry_delay_s,
)
from tradepilot.services.chat import handle_chat

ROOT = Path(__file__).resolve().parents[1]
CATALOG = load_catalog(ROOT / "data" / "sample" / "catalog.csv")
POLICY = DiscountPolicy()
client = TestClient(app)


def conv() -> Conversation:
    return Conversation(id="C-t", state=ConversationState.NEW)


def test_structured_log_and_backoff():
    stream = io.StringIO()
    record = append_log("chat_received", "req-1", "demo", stream=stream, chars=10)
    assert record["event"] == "chat_received" and record["request_id"] == "req-1"
    assert '"event": "chat_received"' in stream.getvalue()
    assert (retry_delay_s(0), retry_delay_s(1), retry_delay_s(2)) == (0.5, 1.0, 2.0)


def test_budget_forces_rules_only_and_breaker_opens():
    tracker = CostTracker(daily_budget_usd=0.000001)
    tracker.record(LLMCallRecord(
        tenant="t", conversation_id="c", node="extract", provider="mock",
        model="m", prompt_version="v", input_tokens=100000, output_tokens=100000,
        cost_usd=1.0, latency_ms=1.0, ok=True))
    assert tracker.rules_only_mode("t") is True
    assert tracker.rules_only_mode("other") is False

    breaker = CircuitBreaker(failures_to_open=2, cooldown_s=0.05)
    assert breaker.allow_model()
    breaker.record_failure()
    assert breaker.allow_model()
    breaker.record_failure()
    assert not breaker.allow_model()
    time.sleep(0.06)
    assert breaker.allow_model()  # cooldown passed -> half-open probe allowed
    breaker.record_success()
    assert breaker.consecutive_failures == 0


def test_wrong_unit_clarifies_instead_of_quoting():
    result = handle_chat("need 5 tons cement", CATALOG, POLICY, conv())
    assert result.outcome == "clarify"
    assert any("per bag" in q for q in [result.replies[0]])


def test_same_family_unit_quotes_normally():
    result = handle_chat("need 100 bags cement", CATALOG, POLICY, conv())
    assert result.outcome == "quote"
    assert result.quote is not None and result.quote.status == QuoteStatus.PENDING_APPROVAL


def test_metrics_endpoint_lists_tenants():
    handle_chat("need cement", CATALOG, POLICY, conv(), tenant_id="demo")
    response = client.get("/v1/metrics", headers={"X-API-Key": ""})
    assert response.status_code == 200
    assert "demo" in response.json()
