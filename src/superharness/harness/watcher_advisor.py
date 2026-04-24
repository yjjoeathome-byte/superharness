"""WatcherHealthAdvisor — phi4-mini or rule-based health decisions for the watcher."""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import HarnessConfig
from .fallback import RuleBasedFallback
from .model_client import HarnessDecision, OllamaHarnessClient


@dataclass
class WatcherState:
    heartbeat_age_s: int | None = None
    lock_age_s: int | None = None
    lock_pid_alive: bool = True
    inbox_pending: int = 0
    owners_available: list[str] = field(default_factory=list)


class WatcherHealthAdvisor:
    """Asks phi4-mini for the watcher action. Falls back to rules when unavailable."""

    def __init__(self, config: HarnessConfig) -> None:
        self._config = config
        self._client = OllamaHarnessClient(config)
        self._fallback = RuleBasedFallback()
        self._model_available: bool | None = None  # cached per-run

    def assess(self, state: WatcherState) -> HarnessDecision:
        context = {
            "heartbeat_age_s": state.heartbeat_age_s,
            "lock_age_s": state.lock_age_s,
            "lock_pid_alive": state.lock_pid_alive,
            "inbox_pending": state.inbox_pending,
            "owners_available": state.owners_available,
        }
        if self._is_model_available():
            return self._client.decide(context)
        return self._fallback.decide(context)

    def _is_model_available(self) -> bool:
        if self._model_available is None:
            self._model_available = self._client.ping()
        return self._model_available
