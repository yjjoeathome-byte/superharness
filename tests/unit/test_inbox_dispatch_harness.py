"""Tests for harness routing integration in inbox_dispatch."""
from unittest.mock import patch

import pytest

from superharness.commands.inbox_dispatch import _resolve_owner


def test_returns_item_to_when_no_harness_config(tmp_path):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()
    result = _resolve_owner("claude-code", "task-1", str(tmp_path))
    assert result == "claude-code"


def test_returns_item_to_when_harness_disabled(tmp_path):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()
    import yaml
    (harness_dir / "harness.yaml").write_text(yaml.dump({"enabled": False}))
    result = _resolve_owner("claude-code", "task-1", str(tmp_path))
    assert result == "claude-code"


def test_returns_item_to_when_no_owners_configured(tmp_path):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()
    import yaml
    (harness_dir / "harness.yaml").write_text(yaml.dump({"enabled": True, "owners": []}))
    result = _resolve_owner("claude-code", "task-1", str(tmp_path))
    assert result == "claude-code"


def test_advisor_suggestion_overrides_item_to(tmp_path):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()
    import yaml
    data = {
        "enabled": True,
        "owners": [
            {"id": "claude-code", "cli": "claude"},
            {"id": "codex-cli", "cli": "codex"},
        ],
    }
    (harness_dir / "harness.yaml").write_text(yaml.dump(data))

    with patch(
        "superharness.harness.orchestrator_advisor.OrchestratorDispatchAdvisor.advise",
        return_value="codex-cli",
    ):
        result = _resolve_owner("claude-code", "task-1", str(tmp_path))

    assert result == "codex-cli"


def test_returns_original_when_advisor_returns_none(tmp_path):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()
    import yaml
    data = {
        "enabled": True,
        "owners": [{"id": "claude-code", "cli": "claude"}],
    }
    (harness_dir / "harness.yaml").write_text(yaml.dump(data))

    with patch(
        "superharness.harness.orchestrator_advisor.OrchestratorDispatchAdvisor.advise",
        return_value=None,
    ):
        result = _resolve_owner("claude-code", "task-1", str(tmp_path))

    assert result == "claude-code"


def test_never_raises_on_unexpected_error(tmp_path):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()

    with patch(
        "superharness.harness.config.load_harness_config",
        side_effect=RuntimeError("boom"),
    ):
        result = _resolve_owner("claude-code", "task-1", str(tmp_path))

    assert result == "claude-code"


# ---------------------------------------------------------------------------
# Iteration 11: auto-failover tests
# ---------------------------------------------------------------------------

def _make_harness_yaml(tmp_path):
    import yaml
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir(exist_ok=True)
    data = {
        "enabled": True,
        "owners": [
            {"id": "claude-code", "cli": "claude"},
            {"id": "codex-cli", "cli": "codex"},
            {"id": "gemini-cli", "cli": "gemini"},
        ],
    }
    (harness_dir / "harness.yaml").write_text(yaml.dump(data))


def test_failover_triggered_at_retry_2(tmp_path):
    _make_harness_yaml(tmp_path)
    with patch(
        "superharness.harness.orchestrator_advisor.OrchestratorDispatchAdvisor.advise_failover",
        return_value="claude-code",
    ) as mock_failover:
        result = _resolve_owner("gemini-cli", "task-1", str(tmp_path), retry_count=2)
    mock_failover.assert_called_once()
    assert result == "claude-code"


def test_no_failover_at_retry_1(tmp_path):
    _make_harness_yaml(tmp_path)
    with patch(
        "superharness.harness.orchestrator_advisor.OrchestratorDispatchAdvisor.advise_failover",
    ) as mock_failover:
        _resolve_owner("gemini-cli", "task-1", str(tmp_path), retry_count=1)
    mock_failover.assert_not_called()


def test_failover_falls_back_to_original_when_no_alternatives(tmp_path):
    import yaml
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir(exist_ok=True)
    data = {"enabled": True, "owners": [{"id": "gemini-cli", "cli": "gemini"}]}
    (harness_dir / "harness.yaml").write_text(yaml.dump(data))

    with patch(
        "superharness.harness.orchestrator_advisor.OrchestratorDispatchAdvisor.advise_failover",
        return_value=None,
    ):
        result = _resolve_owner("gemini-cli", "task-1", str(tmp_path), retry_count=2)
    assert result == "gemini-cli"


def test_failover_logs_reassignment(tmp_path, capsys):
    _make_harness_yaml(tmp_path)
    with patch(
        "superharness.harness.orchestrator_advisor.OrchestratorDispatchAdvisor.advise_failover",
        return_value="codex-cli",
    ):
        _resolve_owner("gemini-cli", "task-1", str(tmp_path), retry_count=2)
    captured = capsys.readouterr()
    assert "failover" in captured.err
