# Harness Layer: phi4-mini Intelligence for Watcher + Orchestrator

## Goal

Add a local phi4-mini (via Ollama) harness layer that makes the watcher
self-healing and the orchestrator availability-aware — without touching task
content. Task content (decomposition, execution, reporting) stays with owner
agents: claude-cli, codex-cli, gemini-cli, and later vLLM/Qwen32B.

## Architecture

```
launchd
  ├─ com.superharness.ollama          # ollama serve (phi4-mini host)
  ├─ com.superharness.orchestrator    # orchestrator daemon (availability advisor)
  └─ com.superharness.watcher         # watcher daemon (self-healing)

HARNESS LAYER (phi4-mini via Ollama, localhost:11434)
  Watcher  → health decisions: restart / break-lock / skip / escalate
  Orchestrator → routing: which owner is available?

OWNER LAYER (the real intelligence)
  claude-cli    registered, no skill assumptions
  codex-cli     registered, no skill assumptions
  gemini-cli    registered (future)
  vLLM/Qwen32B  registered (future, local endpoint)

MEMORY
  sqlite ReviewStore  ← outcomes accumulate for future data-driven routing
```

**phi4-mini never touches task content.** It only answers operational questions
about process health and owner availability.

Fallback: if Ollama is unreachable, both watcher and orchestrator drop to
rule-based mode and keep running. phi4-mini enhances; it does not gate.

---

## Version Bump

`1.34.3` → `1.35.0` (new feature: harness layer)

---

## Iterations

---

### Iteration 1: HarnessConfig

**RED** — `tests/unit/harness/test_harness_config.py`
- Load defaults when no `harness.yaml` present
- Load values from a temp `harness.yaml`
- Unknown owners are registered without capability assumptions

**GREEN** — `src/superharness/harness/config.py`
- `HarnessConfig` dataclass
- `load_harness_config(project_dir) -> HarnessConfig`
- Defaults: `model=phi4-mini`, `endpoint=http://localhost:11434`, `timeout_ms=2000`, `fallback=rule-based`

**REFACTOR** — single loader, no side effects on import

---

### Iteration 2: OllamaHarnessClient + RuleBasedFallback

**RED** — `tests/unit/harness/test_model_client.py`
- `ping()` returns True when Ollama responds 200
- `ping()` returns False on connection error
- `decide(context)` returns `HarnessDecision` with action + reason + confidence
- Invalid JSON response falls back to `HarnessDecision(action="escalate", reason="parse error")`

**RED** — `tests/unit/harness/test_fallback.py`
- Heartbeat stale >60s → `action=restart`
- Lock age >30min, no pid → `action=break_lock`
- All owners busy → `action=wait`
- Unknown context → `action=continue`

**GREEN** — `src/superharness/harness/model_client.py`
- `HarnessDecision` dataclass: `action`, `reason`, `confidence`
- `OllamaHarnessClient(config: HarnessConfig)`
- `ping() -> bool` — GET `/api/tags`, timeout 1s
- `decide(context: dict) -> HarnessDecision` — POST `/api/chat`, structured JSON prompt

**GREEN** — `src/superharness/harness/fallback.py`
- `RuleBasedFallback`
- `decide(context: dict) -> HarnessDecision`
- Rules: heartbeat age, lock age, owner availability

**REFACTOR** — shared `HarnessDecision` in `model_client.py`, no duplication

---

### Iteration 3: WatcherHealthAdvisor

**RED** — `tests/unit/harness/test_watcher_advisor.py`
- Uses Ollama when available → returns model decision
- Uses fallback when Ollama unavailable → returns rule decision
- Stale heartbeat >60s context → action is `restart`
- Orphaned lock context → action is `break_lock`
- Healthy context → action is `continue`

**GREEN** — `src/superharness/harness/watcher_advisor.py`
- `WatcherState` dataclass: `heartbeat_age_s`, `lock_age_s`, `lock_pid_alive`, `inbox_pending`
- `WatcherHealthAdvisor(config: HarnessConfig)`
- `assess(state: WatcherState) -> HarnessDecision`
- Builds context dict, calls `OllamaHarnessClient.decide()` or `RuleBasedFallback.decide()`

**REFACTOR** — context builder extracted, reusable

---

### Iteration 4: OwnerRegistry

**RED** — `tests/unit/harness/test_owner_registry.py`
- Register owners from config
- `available()` returns owners whose CLI is reachable (mocked)
- No skill/capability assumptions in registry
- All owners unavailable → `available()` returns `[]`

**GREEN** — `src/superharness/harness/owner_registry.py`
- `Owner` dataclass: `id`, `cli` or `endpoint` (no skills, no queue)
- `OwnerRegistry(owners: list[Owner])`
- `available() -> list[str]` — checks process reachability via `which <cli>`
- `from_config(config: HarnessConfig) -> OwnerRegistry`

**REFACTOR** — availability check isolated, mockable

---

### Iteration 5: OrchestratorDispatchAdvisor

**RED** — `tests/unit/harness/test_orchestrator_advisor.py`
- Single owner available → routes to that owner
- Multiple owners available → round-robin (first available)
- No owners available → returns `None` (watcher re-queues)
- Does NOT use task content for routing decision (no skill assumptions)

**GREEN** — `src/superharness/harness/orchestrator_advisor.py`
- `OrchestratorDispatchAdvisor(registry: OwnerRegistry, config: HarnessConfig)`
- `advise(task_id: str, available_owners: list[str]) -> str | None`
- Round-robin state persisted in memory only (reset on restart)

**REFACTOR** — round-robin counter isolated

---

### Iteration 6: ReviewStore

**RED** — `tests/unit/harness/test_review_store.py`
- Record outcome (owner, task_type, duration_s, score, failed)
- Query stats per owner: avg_score, avg_duration, fail_rate, task_count
- Empty store returns zero stats
- Store persists across instantiations (sqlite file)

**GREEN** — `src/superharness/harness/review_store.py`
- `ReviewStore(db_path: str)`
- `record(owner, task_type, duration_s, score, failed)` — INSERT
- `stats(owner) -> OwnerStats` — SELECT aggregate
- Schema auto-created on first instantiation

**REFACTOR** — schema migration guard, no raw string SQL outside module

---

### Iteration 7: Wire into Watcher

**RED** — `tests/unit/test_inbox_watch_harness.py`
- When WatcherHealthAdvisor returns `action=break_lock`, watcher breaks the lock
- When advisor returns `action=restart`, watcher exits with restart code
- When advisor returns `action=continue`, watcher proceeds normally
- Advisor is not called when harness is disabled in config

**GREEN** — `src/superharness/commands/inbox_watch.py`
- Import `WatcherHealthAdvisor` lazily (no hard dep on Ollama at import time)
- Call advisor at start of each watch cycle, before lock acquisition
- Act on returned action: `continue` / `break_lock` / `restart` / `skip` / `escalate`

**REFACTOR** — advisor call isolated in `_run_health_check(project_dir)` helper

---

### Iteration 8: Wire into Dispatch Routing

**RED** — `tests/unit/test_inbox_dispatch_harness.py`
- When advisor returns an owner → dispatch uses that owner
- When advisor returns None → dispatch falls back to task's `to` field
- When harness disabled → dispatch ignores advisor, uses task's `to` field directly

**GREEN** — `src/superharness/commands/inbox_dispatch.py`
- Import `OrchestratorDispatchAdvisor` + `OwnerRegistry` lazily
- Before routing, call `advisor.advise(task_id, available_owners)`
- Override routing only when advisor returns a non-None owner

**REFACTOR** — routing decision extracted into `_resolve_owner(item, advisor)` helper

---

### Iteration 9: Launchd Scripts

No TDD (shell scripts). Write + manual smoke test documented.

**NEW** — `src/superharness/scripts/install-launchd-ollama.sh`
- Generates `com.superharness.ollama.plist`
- `ollama serve` as `KeepAlive=true` service
- Starts before watcher/orchestrator (no explicit `RequireALL`, launchd ordering by socket)

**NEW** — `src/superharness/scripts/install-launchd-orchestrator.sh`
- Generates `com.superharness.orchestrator.plist`
- Orchestrator daemon as `KeepAlive=true` service
- Soft dependency: polls Ollama on boot, degrades to rule-based if unavailable

**UPDATE** — `src/superharness/scripts/install-launchd-inbox-watcher.sh`
- Document dependency on ollama + orchestrator in script header comments

---

### Iteration 10: harness.yaml + model_router extension

**GREEN** — `src/superharness/engine/models.yaml`
- Add `harness` entry: `phi4-mini` via Ollama endpoint

**GREEN** — `src/superharness/engine/model_router.py`
- Add `harness-local` owner to `MODEL_MAP`:
  `{"mini": "phi4-mini", "standard": "phi4-mini", "max": "phi4-mini"}`
- All harness decisions route through phi4-mini regardless of tier

---

## File Map

```
src/superharness/
  harness/
    __init__.py
    config.py              # HarnessConfig, load_harness_config()
    model_client.py        # OllamaHarnessClient, HarnessDecision
    fallback.py            # RuleBasedFallback
    watcher_advisor.py     # WatcherHealthAdvisor, WatcherState
    orchestrator_advisor.py # OrchestratorDispatchAdvisor
    owner_registry.py      # OwnerRegistry, Owner
    review_store.py        # ReviewStore, OwnerStats
  commands/
    inbox_watch.py         # +wire WatcherHealthAdvisor
    inbox_dispatch.py      # +wire OrchestratorDispatchAdvisor
  engine/
    model_router.py        # +harness-local entry
    models.yaml            # +phi4-mini entry
  scripts/
    install-launchd-ollama.sh        # NEW
    install-launchd-orchestrator.sh  # NEW

tests/unit/harness/
    __init__.py
    test_harness_config.py
    test_model_client.py
    test_fallback.py
    test_watcher_advisor.py
    test_owner_registry.py
    test_orchestrator_advisor.py
    test_review_store.py
tests/unit/
    test_inbox_watch_harness.py
    test_inbox_dispatch_harness.py
```

---

## Startup Order (launchd)

```
1. com.superharness.ollama.plist       → ollama serve (phi4-mini)
2. com.superharness.orchestrator.plist → orchestrator daemon
3. com.superharness.watcher.plist      → watcher daemon
```

Watcher polls Ollama on boot (max 10s). Falls back to rule-based if unavailable.

---

## harness.yaml (project-level, optional)

```yaml
harness_model:
  provider: ollama
  model: phi4-mini
  endpoint: http://localhost:11434
  timeout_ms: 2000
  fallback: rule-based

owners:
  - id: claude-code
    cli: claude
  - id: codex-cli
    cli: codex
  - id: gemini-cli
    cli: gemini        # future
  - id: vllm-qwen32b
    endpoint: http://localhost:8000   # future
```

All owners equal. No skills assigned. Outcomes feed ReviewStore over time.

---

### Iteration 11: Auto-Failover on Retry Exhaustion

Triggered by Gemini's analysis: when a task has failed 2+ times on its assigned
owner (auth block, crash, env issue), the orchestrator should automatically
reassign to a different available owner rather than waiting for manual recovery.

**RED** — `tests/unit/harness/test_orchestrator_advisor.py`
- `advise_failover(task_id, failing_owner, available_owners)` excludes failing owner
- Returns another available owner when one exists
- Returns None when no other owners available
- Still uses phi4-mini / round-robin for selection within the remaining pool

**RED** — `tests/unit/test_inbox_dispatch_harness.py`
- `_resolve_owner(..., retry_count=2)` triggers failover path
- `_resolve_owner(..., retry_count=1)` uses normal routing
- Failover returns a different owner than `item_to`
- Failover falls back to `item_to` when no alternatives available

**GREEN** — `src/superharness/harness/orchestrator_advisor.py`
- `advise_failover(task_id, failing_owner, available_owners) -> str | None`
- Filters out `failing_owner` from candidates
- Delegates to `advise()` with the filtered pool

**GREEN** — `src/superharness/commands/inbox_dispatch.py`
- `_resolve_owner(item_to, task_id, project_dir, retry_count=0)`
- When `retry_count >= 2`: call `advisor.advise_failover()` instead of `advisor.advise()`
- Log: `[harness] failover: task {task_id} retry={retry_count}, {failing} → {new}`
- Pass `item_retry_count` at the call site

**REFACTOR** — failover threshold extracted as `FAILOVER_RETRY_THRESHOLD = 2`
