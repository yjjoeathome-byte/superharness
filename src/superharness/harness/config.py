"""HarnessConfig — load harness.yaml with defaults."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class OwnerConfig:
    id: str
    cli: str | None = None
    endpoint: str | None = None


@dataclass
class HarnessModelConfig:
    provider: str = "ollama"
    model: str = "phi4-mini"
    endpoint: str = "http://localhost:11434"
    timeout_ms: int = 2000
    fallback: str = "rule-based"


@dataclass
class HarnessConfig:
    model: HarnessModelConfig = field(default_factory=HarnessModelConfig)
    owners: list[OwnerConfig] = field(default_factory=list)
    enabled: bool = True


def load_harness_config(project_dir: str) -> HarnessConfig:
    """Load harness.yaml from .superharness/. Returns defaults if absent."""
    path = os.path.join(project_dir, ".superharness", "harness.yaml")
    if not os.path.isfile(path):
        return HarnessConfig()
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception:
        return HarnessConfig()

    m = data.get("harness_model", {})
    model_cfg = HarnessModelConfig(
        provider=m.get("provider", "ollama"),
        model=m.get("model", "phi4-mini"),
        endpoint=m.get("endpoint", "http://localhost:11434"),
        timeout_ms=int(m.get("timeout_ms", 2000)),
        fallback=m.get("fallback", "rule-based"),
    )

    owners = [
        OwnerConfig(
            id=str(o["id"]),
            cli=o.get("cli"),
            endpoint=o.get("endpoint"),
        )
        for o in data.get("owners", [])
        if isinstance(o, dict) and o.get("id")
    ]

    return HarnessConfig(
        model=model_cfg,
        owners=owners,
        enabled=bool(data.get("enabled", True)),
    )
