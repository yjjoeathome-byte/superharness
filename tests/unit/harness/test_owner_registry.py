"""Tests for OwnerRegistry."""
from unittest.mock import patch

import pytest

from superharness.harness.config import HarnessConfig, OwnerConfig
from superharness.harness.owner_registry import Owner, OwnerRegistry


def _registry(*owner_ids_clis):
    owners = [Owner(id=oid, cli=cli) for oid, cli in owner_ids_clis]
    return OwnerRegistry(owners)


def test_all_ids_returns_registered_owners():
    reg = _registry(("claude-code", "claude"), ("codex-cli", "codex"))
    assert reg.all_ids() == ["claude-code", "codex-cli"]


def test_available_returns_owners_with_cli_on_path():
    reg = _registry(("claude-code", "claude"), ("codex-cli", "codex"))
    with patch("shutil.which", side_effect=lambda c: "/usr/bin/" + c if c == "claude" else None):
        available = reg.available()
    assert available == ["claude-code"]


def test_available_empty_when_no_cli_found():
    reg = _registry(("claude-code", "claude"), ("codex-cli", "codex"))
    with patch("shutil.which", return_value=None):
        available = reg.available()
    assert available == []


def test_no_skill_assumptions_on_owner():
    owner = Owner(id="claude-code", cli="claude")
    assert not hasattr(owner, "skills")
    assert not hasattr(owner, "queue")
    assert not hasattr(owner, "capabilities")


def test_from_config():
    cfg = HarnessConfig(
        owners=[
            OwnerConfig(id="claude-code", cli="claude"),
            OwnerConfig(id="gemini-cli", cli="gemini"),
        ]
    )
    reg = OwnerRegistry.from_config(cfg)
    assert reg.all_ids() == ["claude-code", "gemini-cli"]


def test_endpoint_owner_checked_via_http():
    owners = [Owner(id="vllm-qwen32b", endpoint="http://localhost:8000")]
    reg = OwnerRegistry(owners)
    with patch("superharness.harness.owner_registry._endpoint_reachable", return_value=True):
        assert reg.available() == ["vllm-qwen32b"]
    with patch("superharness.harness.owner_registry._endpoint_reachable", return_value=False):
        assert reg.available() == []
