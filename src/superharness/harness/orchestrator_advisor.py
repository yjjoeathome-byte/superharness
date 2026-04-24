"""OrchestratorDispatchAdvisor — availability-first owner routing.

Routes by availability only. No skill assumptions. phi4-mini picks from the
available list; falls back to round-robin when Ollama is unavailable.
"""
from __future__ import annotations

from .config import HarnessConfig
from .model_client import OllamaHarnessClient
from .owner_registry import OwnerRegistry


class OrchestratorDispatchAdvisor:
    def __init__(self, registry: OwnerRegistry, config: HarnessConfig) -> None:
        self._registry = registry
        self._client = OllamaHarnessClient(config)
        self._rr_index = 0
        self._model_available: bool | None = None

    def advise(self, task_id: str, available_owners: list[str] | None = None) -> str | None:
        """Return owner id to route to, or None if no owner is available."""
        owners = available_owners if available_owners is not None else self._registry.available()
        if not owners:
            return None
        if len(owners) == 1:
            return owners[0]

        if self._is_model_available():
            owner = self._client.route(task_id, owners)
            if owner and owner in owners:
                return owner

        return self._round_robin(owners)

    def advise_failover(
        self,
        task_id: str,
        failing_owner: str,
        available_owners: list[str] | None = None,
    ) -> str | None:
        """Return an alternative owner, excluding failing_owner.

        Called when a task has exhausted retries on its assigned owner.
        Returns None when no alternatives exist.
        """
        pool = available_owners if available_owners is not None else self._registry.available()
        candidates = [o for o in pool if o != failing_owner]
        if not candidates:
            return None
        return self.advise(task_id, available_owners=candidates)

    def _round_robin(self, owners: list[str]) -> str:
        idx = self._rr_index % len(owners)
        self._rr_index += 1
        return owners[idx]

    def _is_model_available(self) -> bool:
        if self._model_available is None:
            self._model_available = self._client.ping()
        return self._model_available
