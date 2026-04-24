from __future__ import annotations

import logging
import os
import sqlite3
from dataclasses import dataclass, field

import yaml

from superharness.engine.state_errors import StateError
from superharness.engine import yaml_sync

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TableDrift:
    table: str
    only_in_db: int
    only_in_yaml: int
    mismatched: int


@dataclass(frozen=True)
class ParityReport:
    checked_at: str
    healthy: bool
    drifts: list[TableDrift]
    yaml_sync_lag: int


def check_parity(
    conn: sqlite3.Connection,
    project_dir: str,
) -> ParityReport:
    """Compare SQLite rows against YAML files. Returns full report without mutating state."""
    from superharness.engine.db import now_iso

    checked_at = now_iso()
    drifts: list[TableDrift] = []

    drifts.append(_check_tasks(conn, project_dir))
    drifts.append(_check_inbox(conn, project_dir))

    try:
        lag = conn.execute(
            "SELECT COUNT(*) FROM yaml_sync_queue WHERE status='pending'"
        ).fetchone()[0]
    except sqlite3.Error as exc:
        logger.warning("parity: could not read yaml_sync_queue: %s", exc)
        lag = -1

    healthy = all(
        d.only_in_db == 0 and d.only_in_yaml == 0 and d.mismatched == 0
        for d in drifts
    )
    return ParityReport(checked_at=checked_at, healthy=healthy, drifts=drifts, yaml_sync_lag=lag)


def heal_parity(
    conn: sqlite3.Connection,
    project_dir: str,
    report: ParityReport,
) -> int:
    """Re-enqueue sync ops for drifted rows found only in DB. Does not heal only_in_yaml.

    Returns count of ops enqueued.
    """
    from superharness.engine.db import now_iso

    enqueued = 0
    now = now_iso()

    for drift in report.drifts:
        if drift.table == "tasks" and drift.only_in_db > 0:
            enqueued += _heal_tasks(conn, project_dir, now)
        elif drift.table == "inbox" and drift.only_in_db > 0:
            enqueued += _heal_inbox(conn, project_dir, now)

    return enqueued


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _load_yaml_list(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict) and "tasks" in data:
        tasks = data["tasks"]
        return [t for t in tasks if isinstance(t, dict)] if isinstance(tasks, list) else []
    return []


def _check_tasks(conn: sqlite3.Connection, project_dir: str) -> TableDrift:
    contract_path = os.path.join(project_dir, ".superharness", "contract.yaml")
    yaml_tasks = {t["id"] for t in _load_yaml_list(contract_path) if "id" in t}

    try:
        db_ids = {r[0] for r in conn.execute("SELECT id FROM tasks").fetchall()}
    except sqlite3.Error as exc:
        logger.warning("parity tasks: db read failed: %s", exc)
        db_ids = set()

    only_db = len(db_ids - yaml_tasks)
    only_yaml = len(yaml_tasks - db_ids)
    mismatched = 0  # fine-grained field comparison deferred to a later iteration
    return TableDrift(table="tasks", only_in_db=only_db, only_in_yaml=only_yaml, mismatched=mismatched)


def _check_inbox(conn: sqlite3.Connection, project_dir: str) -> TableDrift:
    inbox_path = os.path.join(project_dir, ".superharness", "inbox.yaml")
    yaml_items = {i["id"] for i in _load_yaml_list(inbox_path) if "id" in i}

    try:
        db_ids = {r[0] for r in conn.execute("SELECT id FROM inbox").fetchall()}
    except sqlite3.Error as exc:
        logger.warning("parity inbox: db read failed: %s", exc)
        db_ids = set()

    only_db = len(db_ids - yaml_items)
    only_yaml = len(yaml_items - db_ids)
    return TableDrift(table="inbox", only_in_db=only_db, only_in_yaml=only_yaml, mismatched=0)


def _heal_tasks(conn: sqlite3.Connection, project_dir: str, now: str) -> int:
    """Re-enqueue upsert_task ops for tasks in DB that are missing from YAML."""
    contract_path = os.path.join(project_dir, ".superharness", "contract.yaml")
    yaml_tasks = {t["id"] for t in _load_yaml_list(contract_path) if "id" in t}

    try:
        rows = conn.execute(
            "SELECT id, title, owner, status FROM tasks"
        ).fetchall()
    except sqlite3.Error as exc:
        logger.warning("heal_tasks: db read failed: %s", exc)
        return 0

    count = 0
    for row in rows:
        if row["id"] not in yaml_tasks:
            try:
                yaml_sync.enqueue_op(
                    conn,
                    op_type="upsert_task",
                    payload={"id": row["id"], "title": row["title"],
                             "owner": row["owner"], "status": row["status"]},
                    now=now,
                )
                conn.commit()
                count += 1
            except StateError as exc:
                logger.warning("heal_tasks: enqueue failed for %s: %s", row["id"], exc)
    return count


def _heal_inbox(conn: sqlite3.Connection, project_dir: str, now: str) -> int:
    """Re-enqueue update_inbox ops for inbox rows missing from YAML."""
    inbox_path = os.path.join(project_dir, ".superharness", "inbox.yaml")
    yaml_items = {i["id"] for i in _load_yaml_list(inbox_path) if "id" in i}

    try:
        rows = conn.execute(
            "SELECT id, task_id, target_agent, status FROM inbox"
        ).fetchall()
    except sqlite3.Error as exc:
        logger.warning("heal_inbox: db read failed: %s", exc)
        return 0

    count = 0
    for row in rows:
        if row["id"] not in yaml_items:
            try:
                yaml_sync.enqueue_op(
                    conn,
                    op_type="update_inbox",
                    payload={"id": row["id"], "task_id": row["task_id"],
                             "target_agent": row["target_agent"], "status": row["status"]},
                    now=now,
                )
                conn.commit()
                count += 1
            except StateError as exc:
                logger.warning("heal_inbox: enqueue failed for %s: %s", row["id"], exc)
    return count
