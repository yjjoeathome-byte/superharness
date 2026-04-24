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
