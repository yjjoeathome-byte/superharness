"""RuleBasedFallback — deterministic health decisions when phi4-mini is unavailable."""
from __future__ import annotations

from .model_client import HarnessDecision

_HEARTBEAT_STALE_SECONDS = 60
_LOCK_STALE_SECONDS = 1800  # 30 minutes


class RuleBasedFallback:
    """Deterministic rule engine. Same interface as OllamaHarnessClient.decide()."""

    def decide(self, context: dict) -> HarnessDecision:
        hb_age = context.get("heartbeat_age_s")
        lock_age = context.get("lock_age_s")
        lock_pid_alive = context.get("lock_pid_alive", True)

        if hb_age is not None and hb_age > _HEARTBEAT_STALE_SECONDS:
            return HarnessDecision(
                action="restart",
                reason=f"heartbeat stale ({hb_age}s > {_HEARTBEAT_STALE_SECONDS}s)",
                confidence=1.0,
            )

        if (
            lock_age is not None
            and lock_age > _LOCK_STALE_SECONDS
            and not lock_pid_alive
        ):
            return HarnessDecision(
                action="break_lock",
                reason=f"lock stale ({lock_age}s > {_LOCK_STALE_SECONDS}s), no pid",
                confidence=1.0,
            )

        if "owners_available" in context:
            owners_available = context["owners_available"]
            if isinstance(owners_available, list) and len(owners_available) == 0:
                return HarnessDecision(
                    action="wait",
                    reason="no owners available",
                    confidence=1.0,
                )

        return HarnessDecision(action="continue", reason="all clear", confidence=1.0)
