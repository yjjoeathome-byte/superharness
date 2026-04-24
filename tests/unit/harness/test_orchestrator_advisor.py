"""Tests for OrchestratorDispatchAdvisor."""
from unittest.mock import MagicMock, patch

import pytest

from superharness.harness.config import HarnessConfig
from superharness.harness.orchestrator_advisor import OrchestratorDispatchAdvisor
from superharness.harness.owner_registry import OwnerRegistry


def _advisor(owners=None, model_available=False):
    cfg = HarnessConfig()
    registry = OwnerRegistry([])
    adv = OrchestratorDispatchAdvisor(registry, cfg)
    adv._model_available = model_available
    return adv


def test_returns_single_available_owner():
    adv = _advisor()
    result = adv.advise("task-1", available_owners=["claude-code"])
    assert result == "claude-code"


def test_returns_none_when_no_owners():
    adv = _advisor()
    result = adv.advise("task-1", available_owners=[])
    assert result is None


def test_round_robin_without_model():
    adv = _advisor(model_available=False)
    owners = ["claude-code", "codex-cli"]
    results = [adv.advise(f"task-{i}", available_owners=owners) for i in range(4)]
    assert results == ["claude-code", "codex-cli", "claude-code", "codex-cli"]


def test_uses_model_when_available():
    adv = _advisor(model_available=True)
    adv._client = MagicMock()
    adv._client.route.return_value = "codex-cli"

    result = adv.advise("task-1", available_owners=["claude-code", "codex-cli"])
    assert result == "codex-cli"
    adv._client.route.assert_called_once()


def test_falls_back_to_round_robin_when_model_returns_unknown_owner():
    adv = _advisor(model_available=True)
    adv._client = MagicMock()
    adv._client.route.return_value = "unknown-agent"

    result = adv.advise("task-1", available_owners=["claude-code", "codex-cli"])
    assert result in ("claude-code", "codex-cli")


def test_no_task_content_used_for_routing():
    adv = _advisor(model_available=False)
    owners = ["claude-code", "codex-cli"]
    r1 = adv.advise("feat.complex-architecture", available_owners=owners)
    adv._rr_index = 0
    r2 = adv.advise("fix.trivial-typo", available_owners=owners)
    assert r1 == r2


# ---------------------------------------------------------------------------
# Iteration 11: advise_failover
# ---------------------------------------------------------------------------

def test_failover_excludes_failing_owner():
    adv = _advisor(model_available=False)
    result = adv.advise_failover("task-1", "gemini-cli", ["claude-code", "codex-cli", "gemini-cli"])
    assert result != "gemini-cli"
    assert result in ("claude-code", "codex-cli")


def test_failover_returns_none_when_no_alternatives():
    adv = _advisor(model_available=False)
    result = adv.advise_failover("task-1", "claude-code", ["claude-code"])
    assert result is None


def test_failover_returns_none_when_pool_empty():
    adv = _advisor(model_available=False)
    result = adv.advise_failover("task-1", "claude-code", [])
    assert result is None


def test_failover_uses_round_robin_within_remaining_pool():
    adv = _advisor(model_available=False)
    results = [
        adv.advise_failover(f"task-{i}", "gemini-cli", ["claude-code", "codex-cli", "gemini-cli"])
        for i in range(4)
    ]
    assert set(results) == {"claude-code", "codex-cli"}


def test_failover_uses_model_when_available():
    adv = _advisor(model_available=True)
    adv._client = MagicMock()
    adv._client.route.return_value = "codex-cli"

    result = adv.advise_failover("task-1", "gemini-cli", ["claude-code", "codex-cli", "gemini-cli"])
    assert result == "codex-cli"
    adv._client.route.assert_called_once_with("task-1", ["claude-code", "codex-cli"])
