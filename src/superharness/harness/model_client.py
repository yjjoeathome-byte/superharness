"""OllamaHarnessClient — phi4-mini HTTP client for operational decisions."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from .config import HarnessConfig

VALID_HEALTH_ACTIONS = frozenset(
    {"continue", "restart", "break_lock", "skip", "escalate", "wait"}
)

_HEALTH_PROMPT = """\
You are the health brain of a self-healing multi-agent harness.
Given the system state, return a single JSON decision.
Prefer "continue" unless a clear problem exists.

State:
{state_json}

Reply with ONLY valid JSON (no explanation):
{{"action": "continue|restart|break_lock|skip|escalate|wait", "reason": "<one line>", "confidence": 0.0-1.0}}
"""

_ROUTE_PROMPT = """\
You are a task router. Pick one available owner by round-robin (first in list).
Do NOT use task content — route by position only.

Available owners: {owners}
Task: {task_id}

Reply with ONLY valid JSON (no explanation):
{{"owner": "<id>", "reason": "<one line>", "confidence": 0.0-1.0}}
"""


@dataclass
class HarnessDecision:
    action: str
    reason: str
    confidence: float = 1.0


class OllamaHarnessClient:
    """HTTP client for phi4-mini via Ollama. Never raises — returns safe defaults."""

    def __init__(self, config: HarnessConfig) -> None:
        self._endpoint = config.model.endpoint.rstrip("/")
        self._model = config.model.model
        self._timeout = config.model.timeout_ms / 1000.0

    def ping(self) -> bool:
        """Return True when Ollama is reachable."""
        try:
            with urllib.request.urlopen(
                f"{self._endpoint}/api/tags", timeout=1.0
            ) as resp:
                return resp.status == 200
        except Exception:
            return False

    def decide(self, context: dict) -> HarnessDecision:
        """Ask phi4-mini for a health action given watcher state context."""
        prompt = _HEALTH_PROMPT.format(
            state_json=json.dumps(context, indent=2, default=str)
        )
        return self._chat(prompt, _parse_health)

    def route(self, task_id: str, available_owners: list[str]) -> str | None:
        """Ask phi4-mini which owner should handle task_id. Returns owner id or None."""
        if not available_owners:
            return None
        prompt = _ROUTE_PROMPT.format(
            owners=", ".join(available_owners),
            task_id=task_id,
        )
        decision = self._chat(prompt, _parse_route)
        return decision.action if decision.action else None

    def _chat(self, prompt: str, parser) -> HarnessDecision:
        payload = json.dumps({
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "format": "json",
        }).encode()
        req = urllib.request.Request(
            f"{self._endpoint}/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                raw = json.loads(resp.read().decode())
            content = raw.get("message", {}).get("content", "")
            parsed = json.loads(content)
            return parser(parsed)
        except Exception as exc:
            return HarnessDecision(action="", reason=f"model error: {exc}", confidence=0.0)


def _parse_health(parsed: dict) -> HarnessDecision:
    action = str(parsed.get("action", "continue"))
    if action not in VALID_HEALTH_ACTIONS:
        action = "continue"
    return HarnessDecision(
        action=action,
        reason=str(parsed.get("reason", "")),
        confidence=float(parsed.get("confidence", 0.9)),
    )


def _parse_route(parsed: dict) -> HarnessDecision:
    owner = str(parsed.get("owner", ""))
    return HarnessDecision(
        action=owner,
        reason=str(parsed.get("reason", "")),
        confidence=float(parsed.get("confidence", 0.9)),
    )
