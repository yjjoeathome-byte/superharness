"""Tests for HarnessConfig loading."""
import os
import tempfile

import pytest
import yaml

from superharness.harness.config import (
    HarnessConfig,
    HarnessModelConfig,
    OwnerConfig,
    load_harness_config,
)


def test_defaults_when_no_file(tmp_path):
    cfg = load_harness_config(str(tmp_path))
    assert isinstance(cfg, HarnessConfig)
    assert cfg.model.model == "phi4-mini"
    assert cfg.model.provider == "ollama"
    assert cfg.model.endpoint == "http://localhost:11434"
    assert cfg.model.timeout_ms == 2000
    assert cfg.model.fallback == "rule-based"
    assert cfg.owners == []
    assert cfg.enabled is True


def test_loads_values_from_yaml(tmp_path):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()
    data = {
        "harness_model": {
            "model": "qwen2.5:3b",
            "endpoint": "http://localhost:11435",
            "timeout_ms": 3000,
        },
        "owners": [
            {"id": "claude-code", "cli": "claude"},
            {"id": "codex-cli", "cli": "codex"},
        ],
    }
    (harness_dir / "harness.yaml").write_text(yaml.dump(data))

    cfg = load_harness_config(str(tmp_path))
    assert cfg.model.model == "qwen2.5:3b"
    assert cfg.model.endpoint == "http://localhost:11435"
    assert cfg.model.timeout_ms == 3000
    assert len(cfg.owners) == 2
    assert cfg.owners[0].id == "claude-code"
    assert cfg.owners[0].cli == "claude"
    assert cfg.owners[1].id == "codex-cli"


def test_owners_have_no_skill_assumptions(tmp_path):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()
    data = {
        "owners": [
            {"id": "claude-code", "cli": "claude"},
            {"id": "gemini-cli", "cli": "gemini"},
            {"id": "vllm-qwen32b", "endpoint": "http://localhost:8000"},
        ]
    }
    (harness_dir / "harness.yaml").write_text(yaml.dump(data))

    cfg = load_harness_config(str(tmp_path))
    for owner in cfg.owners:
        assert not hasattr(owner, "skills")
        assert not hasattr(owner, "queue")
        assert not hasattr(owner, "capabilities")


def test_invalid_yaml_returns_defaults(tmp_path):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()
    (harness_dir / "harness.yaml").write_text(":::invalid:::yaml:::")

    cfg = load_harness_config(str(tmp_path))
    assert cfg.model.model == "phi4-mini"
    assert cfg.owners == []


def test_enabled_flag(tmp_path):
    harness_dir = tmp_path / ".superharness"
    harness_dir.mkdir()
    data = {"enabled": False}
    (harness_dir / "harness.yaml").write_text(yaml.dump(data))

    cfg = load_harness_config(str(tmp_path))
    assert cfg.enabled is False
