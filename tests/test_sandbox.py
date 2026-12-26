"""Sandbox isolation + expiry (no network, no secrets)."""
import time

from tradepilot.demo.sandbox import SandboxRegistry


def test_two_boxes_never_share_state():
    reg = SandboxRegistry()
    a = reg.get_or_create(None)
    b = reg.get_or_create(None)
    assert a.code != b.code
    a.quotes["Q-1"] = {"total": "100.00"}
    assert "Q-1" not in b.quotes


def test_same_code_keeps_state_across_refresh():
    reg = SandboxRegistry()
    a = reg.get_or_create(None)
    a.handoffs.append({"reason": "credit_terms"})
    same = reg.get_or_create(a.code)
    assert same.handoffs == [{"reason": "credit_terms"}]


def test_expired_and_reset_boxes_start_empty():
    reg = SandboxRegistry(ttl_s=0.01)
    a = reg.get_or_create(None)
    a.quotes["Q-9"] = {}
    time.sleep(0.02)
    assert reg.get_or_create(a.code).quotes == {}
    b = reg.get_or_create(None)
    b.quotes["Q-1"] = {}
    assert reg.reset(b.code).quotes == {}
