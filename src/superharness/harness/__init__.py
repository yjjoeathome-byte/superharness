"""Harness layer — phi4-mini (Ollama) intelligence for watcher and orchestrator.

The harness layer provides operational intelligence (self-healing, availability-
based routing) without touching task content. Task content stays with owner agents.
"""
from .config import HarnessConfig, OwnerConfig, load_harness_config
from .model_client import HarnessDecision, OllamaHarnessClient
from .fallback import RuleBasedFallback
from .watcher_advisor import WatcherHealthAdvisor, WatcherState
from .orchestrator_advisor import OrchestratorDispatchAdvisor
from .owner_registry import Owner, OwnerRegistry
from .review_store import OwnerStats, ReviewStore

__all__ = [
    "HarnessConfig",
    "HarnessDecision",
    "OllamaHarnessClient",
    "OwnerConfig",
    "OwnerRegistry",
    "Owner",
    "OrchestratorDispatchAdvisor",
    "OwnerStats",
    "ReviewStore",
    "RuleBasedFallback",
    "WatcherHealthAdvisor",
    "WatcherState",
    "load_harness_config",
]
