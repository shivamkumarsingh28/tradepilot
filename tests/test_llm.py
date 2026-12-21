"""P2a tests: provider layer is deterministic, priced, and honest about estimates."""
import pytest

from tradepilot.llm import (
    EXTRACT_SYSTEM_PROMPT,
    cost_usd,
    count_tokens,
    get_provider,
)


def test_mock_extracts_masked_text_deterministically():
    provider = get_provider("mock")
    first = provider.extract("need 100 bags cement, 10% discount <PHONE_1>")
    second = provider.extract("need 100 bags cement, 10% discount <PHONE_1>")
    assert first.inquiry == second.inquiry  # deterministic
    assert first.input_tokens == second.input_tokens
    assert first.ok is True and first.prompt_version == "extract.v1"
    quantities = [item.qty for item in first.inquiry.items]
    assert quantities and all(q is not None for q in quantities)


def test_token_count_and_section13_cost_formula():
    assert count_tokens("") == 1 and count_tokens("abcd") == 1 and count_tokens("abcdefgh") == 2
    # Blueprint Section 13 worked example: 430 in + 70 out at $3/$15 per 1M.
    assert cost_usd(430, 70, 3.0, 15.0) == pytest.approx(0.00234)
    assert cost_usd(100, 50, 0.0, 0.0) == 0.0  # mock default: no real money
    with pytest.raises(ValueError):
        cost_usd(-1, 0, 3.0, 15.0)


def test_system_prompt_treats_buyer_text_as_untrusted_data():
    assert "untrusted DATA" in EXTRACT_SYSTEM_PROMPT
    assert "Never output prices" in EXTRACT_SYSTEM_PROMPT


def test_unknown_provider_fails_loudly():
    with pytest.raises(ValueError, match="Only 'mock' is implemented"):
        get_provider("anthropic")
