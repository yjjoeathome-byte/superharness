"""Tests for RuleBasedFallback."""
import pytest

from superharness.harness.fallback import RuleBasedFallback


@pytest.fixture
def fb():
    return RuleBasedFallback()


def test_continue_on_healthy_state(fb):
    decision = fb.decide({"heartbeat_age_s": 10, "lock_age_s": 60, "lock_pid_alive": True})
    assert decision.action == "continue"


def test_restart_on_stale_heartbeat(fb):
    decision = fb.decide({"heartbeat_age_s": 120})
    assert decision.action == "restart"


def test_break_lock_on_stale_lock_no_pid(fb):
    decision = fb.decide({"lock_age_s": 2000, "lock_pid_alive": False})
    assert decision.action == "break_lock"


def test_no_break_lock_when_pid_alive(fb):
    decision = fb.decide({"lock_age_s": 2000, "lock_pid_alive": True})
    assert decision.action != "break_lock"


def test_wait_when_no_owners(fb):
    decision = fb.decide({"owners_available": []})
    assert decision.action == "wait"


def test_continue_when_owners_present(fb):
    decision = fb.decide({"owners_available": ["claude-code"]})
    assert decision.action == "continue"


def test_unknown_context_returns_continue(fb):
    decision = fb.decide({})
    assert decision.action == "continue"


def test_confidence_is_one_for_rule_decisions(fb):
    decision = fb.decide({"heartbeat_age_s": 200})
    assert decision.confidence == 1.0
