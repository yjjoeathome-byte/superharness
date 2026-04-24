"""ReviewStore — SQLite store for per-owner task outcomes.

Outcomes accumulate over time and will feed data-driven routing in a future
iteration. For now: write outcomes, read aggregate stats.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

_SCHEMA = """
CREATE TABLE IF NOT EXISTS outcomes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    owner       TEXT    NOT NULL,
    task_type   TEXT    NOT NULL DEFAULT '',
    duration_s  REAL    NOT NULL DEFAULT 0,
    score       REAL    NOT NULL DEFAULT 0,
    failed      INTEGER NOT NULL DEFAULT 0,
    recorded_at TEXT    NOT NULL DEFAULT (datetime('now'))
);
"""


@dataclass
class OwnerStats:
    owner: str
    task_count: int = 0
    avg_score: float = 0.0
    avg_duration_s: float = 0.0
    fail_rate: float = 0.0


class ReviewStore:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def record(
        self,
        owner: str,
        task_type: str,
        duration_s: float,
        score: float,
        failed: bool,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO outcomes (owner, task_type, duration_s, score, failed) "
                "VALUES (?, ?, ?, ?, ?)",
                (owner, task_type, duration_s, score, int(failed)),
            )

    def stats(self, owner: str) -> OwnerStats:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) as cnt, AVG(score) as avg_score, "
                "AVG(duration_s) as avg_dur, AVG(failed) as fail_rate "
                "FROM outcomes WHERE owner = ?",
                (owner,),
            ).fetchone()
        if not row or row["cnt"] == 0:
            return OwnerStats(owner=owner)
        return OwnerStats(
            owner=owner,
            task_count=int(row["cnt"]),
            avg_score=float(row["avg_score"] or 0),
            avg_duration_s=float(row["avg_dur"] or 0),
            fail_rate=float(row["fail_rate"] or 0),
        )
