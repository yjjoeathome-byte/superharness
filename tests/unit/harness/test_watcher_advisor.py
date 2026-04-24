"""Tests for WatcherHealthAdvisor."""
from unittest.mock import MagicMock, patch

import pytest

from superharness.harness.config import HarnessConfig
from superharness.harness.model_client import HarnessDecision
from superharness.harness.watcher_advisor import WatcherHealthAdvisor, WatcherState


def _make_advisor(model_available=True):
    cfg = HarnessConfig()
    advisor = WatcherHealthAdvisor(cfg)
    advisor._model_available = model_available
    return advisor


def test_uses_model_when_available():
    advisor = _make_advisor(model_available=True)
    expected = HarnessDecision(action="continue", reason="ok", confidence=0.9)
    advisor._client = MagicMock()
    advisor._client.decide.return_value = expected

    state = WatcherState(heartbeat_age_s=5)
    result = advisor.assess(state)

    advisor._client.decide.assert_called_once()
    assert result.action == "continue"


def test_uses_fallback_when_model_unavailable():
    advisor = _make_advisor(model_available=False)
    state = WatcherState(heartbeat_age_s=120)
    result = advisor.assess(state)
    assert result.action == "restart"


def test_stale_heartbeat_via_fallback():
    advisor = _make_advisor(model_available=False)
    state = WatcherState(heartbeat_age_s=200)
    result = advisor.assess(state)
    assert result.action == "restart"


def test_break_lock_via_fallback():
    advisor = _make_advisor(model_available=False)
    state = WatcherState(lock_age_s=2000, lock_pid_alive=False)
    result = advisor.assess(state)
    assert result.action == "break_lock"


def test_healthy_state_returns_continue():
    advisor = _make_advisor(model_available=False)
    state = WatcherState(
        heartbeat_age_s=5,
        lock_age_s=10,
        lock_pid_alive=True,
        owners_available=["claude-code"],
    )
    result = advisor.assess(state)
    assert result.action == "continue"


def test_model_ping_determines_availability():
    cfg = HarnessConfig()
    advisor = WatcherHealthAdvisor(cfg)
    with patch.object(advisor._client, "ping", return_value=False):
        assert advisor._is_model_available() is False
    with patch.object(advisor._client, "ping", return_value=True):
        advisor._model_available = None
        assert advisor._is_model_available() is True
