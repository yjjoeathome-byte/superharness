"""Tests for harness health check integration in inbox_watch."""
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

from superharness.commands.inbox_watch import _run_health_check
from superharness.harness.model_client import HarnessDecision


def test_health_check_runs_without_error(tmp_path):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()
    (harness_dir / "watcher.heartbeat").write_text("2026-01-01T00:00:00Z\n")

    # Should not raise regardless of Ollama availability
    _run_health_check(str(tmp_path))


def test_health_check_disabled_by_config(tmp_path, capsys):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()
    import yaml
    (harness_dir / "harness.yaml").write_text(yaml.dump({"enabled": False}))

    with patch("superharness.harness.watcher_advisor.WatcherHealthAdvisor") as mock_adv:
        _run_health_check(str(tmp_path))
    mock_adv.assert_not_called()


def test_health_check_logs_non_continue_action(tmp_path, capsys):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()

    restart_decision = HarnessDecision(action="restart", reason="stale", confidence=1.0)

    with patch(
        "superharness.harness.watcher_advisor.WatcherHealthAdvisor.assess",
        return_value=restart_decision,
    ):
        with patch("superharness.harness.watcher_advisor.WatcherHealthAdvisor._is_model_available", return_value=False):
            _run_health_check(str(tmp_path))

    captured = capsys.readouterr()
    assert "restart" in captured.err


def test_health_check_silent_on_continue(tmp_path, capsys):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()

    continue_decision = HarnessDecision(action="continue", reason="ok", confidence=1.0)

    with patch(
        "superharness.harness.watcher_advisor.WatcherHealthAdvisor.assess",
        return_value=continue_decision,
    ):
        with patch("superharness.harness.watcher_advisor.WatcherHealthAdvisor._is_model_available", return_value=False):
            _run_health_check(str(tmp_path))

    captured = capsys.readouterr()
    assert "continue" not in captured.err or captured.err == ""


def test_health_check_never_raises(tmp_path):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()

    with patch(
        "superharness.harness.config.load_harness_config",
        side_effect=RuntimeError("unexpected"),
    ):
        _run_health_check(str(tmp_path))  # must not raise
