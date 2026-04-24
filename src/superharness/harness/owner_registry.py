"""OwnerRegistry — tracks registered owners and their availability.

No skills or capabilities are assumed. Availability is determined by whether
the owner's CLI is reachable on PATH (or endpoint responds). Outcomes accumulate
in ReviewStore over time for future data-driven routing.
"""
from __future__ import annotations

import shutil
import urllib.request
from dataclasses import dataclass

from .config import HarnessConfig, OwnerConfig


@dataclass
class Owner:
    id: str
    cli: str | None = None
    endpoint: str | None = None


class OwnerRegistry:
    def __init__(self, owners: list[Owner]) -> None:
        self._owners: list[Owner] = list(owners)

    @classmethod
    def from_config(cls, config: HarnessConfig) -> OwnerRegistry:
        owners = [
            Owner(id=o.id, cli=o.cli, endpoint=o.endpoint)
            for o in config.owners
        ]
        return cls(owners)

    def all_ids(self) -> list[str]:
        return [o.id for o in self._owners]

    def available(self) -> list[str]:
        """Return ids of owners whose CLI exists on PATH or endpoint is reachable."""
        result = []
        for owner in self._owners:
            if owner.cli and shutil.which(owner.cli):
                result.append(owner.id)
            elif owner.endpoint and _endpoint_reachable(owner.endpoint):
                result.append(owner.id)
        return result


def _endpoint_reachable(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=1.0) as resp:
            return resp.status < 500
    except Exception:
        return False
