"""Tests for OllamaHarnessClient."""
from unittest.mock import MagicMock, patch

import pytest

from superharness.harness.config import HarnessConfig, HarnessModelConfig
from superharness.harness.model_client import HarnessDecision, OllamaHarnessClient


def _make_client(timeout_ms=2000, model="phi4-mini"):
    cfg = HarnessConfig(
        model=HarnessModelConfig(
            endpoint="http://localhost:11434",
            model=model,
            timeout_ms=timeout_ms,
        )
    )
    return OllamaHarnessClient(cfg)


class TestPing:
    def test_returns_true_on_200(self):
        client = _make_client()
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        with patch("urllib.request.urlopen", return_value=mock_resp):
            assert client.ping() is True

    def test_returns_false_on_connection_error(self):
        client = _make_client()
        with patch("urllib.request.urlopen", side_effect=OSError("refused")):
            assert client.ping() is False

    def test_returns_false_on_timeout(self):
        import urllib.error
        client = _make_client()
        with patch("urllib.request.urlopen", side_effect=TimeoutError()):
            assert client.ping() is False


class TestDecide:
    def _mock_chat_response(self, content: str):
        import json
        raw = json.dumps({"message": {"content": content}}).encode()
        mock_resp = MagicMock()
        mock_resp.read.return_value = raw
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        return mock_resp

    def test_returns_valid_action(self):
        client = _make_client()
        payload = '{"action": "continue", "reason": "all clear", "confidence": 0.95}'
        with patch("urllib.request.urlopen", return_value=self._mock_chat_response(payload)):
            decision = client.decide({"heartbeat_age_s": 10})
        assert decision.action == "continue"
        assert decision.confidence == 0.95

    def test_invalid_action_defaults_to_continue(self):
        client = _make_client()
        payload = '{"action": "explode", "reason": "bad", "confidence": 0.5}'
        with patch("urllib.request.urlopen", return_value=self._mock_chat_response(payload)):
            decision = client.decide({})
        assert decision.action == "continue"

    def test_model_error_returns_escalate(self):
        client = _make_client()
        with patch("urllib.request.urlopen", side_effect=OSError("down")):
            decision = client.decide({})
        assert decision.action == ""
        assert "model error" in decision.reason
        assert decision.confidence == 0.0


class TestRoute:
    def _mock_chat_response(self, content: str):
        import json
        raw = json.dumps({"message": {"content": content}}).encode()
        mock_resp = MagicMock()
        mock_resp.read.return_value = raw
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        return mock_resp

    def test_returns_valid_owner(self):
        client = _make_client()
        payload = '{"owner": "claude-code", "reason": "first", "confidence": 0.9}'
        with patch("urllib.request.urlopen", return_value=self._mock_chat_response(payload)):
            owner = client.route("task-1", ["claude-code", "codex-cli"])
        assert owner == "claude-code"

    def test_returns_none_for_empty_owners(self):
        client = _make_client()
        owner = client.route("task-1", [])
        assert owner is None

    def test_model_error_returns_none(self):
        client = _make_client()
        with patch("urllib.request.urlopen", side_effect=OSError("down")):
            owner = client.route("task-1", ["claude-code"])
        assert owner is None
