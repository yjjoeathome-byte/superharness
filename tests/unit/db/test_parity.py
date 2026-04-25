from __future__ import annotations

import yaml

from superharness.engine import parity, tasks_dao
from superharness.engine.tasks_dao import TaskRow

T0 = "2026-01-01T00:00:00Z"


def _task(id, status="todo", title="T", owner=None):
    return TaskRow(
        id=id, title=title, owner=owner, status=status, effort=None,
        project_path=None, development_method=None, acceptance_criteria=[],
        test_types=[], out_of_scope=[], definition_of_done=[],
        context=None, tdd=None, version=1, created_at=T0,
        blocked_by=[],
    )


def _setup_sh(tmp_path):
    sh_dir = tmp_path / ".superharness"
    sh_dir.mkdir(exist_ok=True)
    return sh_dir


def test_parity_clean(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)

    tasks_dao.upsert(db_conn, _task("t1"))
    (sh_dir / "contract.yaml").write_text(
        yaml.dump({"tasks": [{"id": "t1"}]})
    )

    report = parity.check_parity(db_conn, project_dir)
    task_drift = next(d for d in report.drifts if d.table == "tasks")
    assert task_drift.only_in_db == 0
    assert task_drift.only_in_yaml == 0


def test_parity_drift_only_in_db(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)

    tasks_dao.upsert(db_conn, _task("t1"))
    tasks_dao.upsert(db_conn, _task("t2"))
    (sh_dir / "contract.yaml").write_text(
        yaml.dump({"tasks": [{"id": "t1"}]})
    )

    report = parity.check_parity(db_conn, project_dir)
    task_drift = next(d for d in report.drifts if d.table == "tasks")
    assert task_drift.only_in_db == 1
    assert not report.healthy


def test_parity_drift_only_in_yaml(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)

    tasks_dao.upsert(db_conn, _task("t1"))
    (sh_dir / "contract.yaml").write_text(
        yaml.dump({"tasks": [{"id": "t1"}, {"id": "t2"}]})
    )

    report = parity.check_parity(db_conn, project_dir)
    task_drift = next(d for d in report.drifts if d.table == "tasks")
    assert task_drift.only_in_yaml == 1
    assert not report.healthy


def test_heal_enqueues_ops(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)

    tasks_dao.upsert(db_conn, _task("t1"))
    tasks_dao.upsert(db_conn, _task("t2"))
    # Only t1 in YAML
    (sh_dir / "contract.yaml").write_text(
        yaml.dump({"tasks": [{"id": "t1"}]})
    )

    report = parity.check_parity(db_conn, project_dir)
    enqueued = parity.heal_parity(db_conn, project_dir, report)
    assert enqueued >= 1


# B1: parity covers handoffs, failures, decisions
def test_parity_covers_handoffs(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)
    handoffs_dir = sh_dir / "handoffs"
    handoffs_dir.mkdir()

    # Write a handoff file (YAML-only, no DB row)
    (handoffs_dir / "plan-t1-20260101.yaml").write_text(
        yaml.dump({"task": "t1", "phase": "plan", "status": "plan_proposed", "date": T0})
    )

    report = parity.check_parity(db_conn, project_dir)
    h_drift = next(d for d in report.drifts if d.table == "handoffs")
    assert h_drift.only_in_yaml >= 1
    assert not report.healthy


def test_parity_covers_failures(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)

    # DB-only failure row
    db_conn.execute(
        "INSERT INTO failures (task_id, agent, pattern, error_snippet, created_at)"
        " VALUES ('t1','claude-code','timeout','err',?)", (T0,)
    )
    db_conn.commit()
    (sh_dir / "failures.yaml").write_text(yaml.dump({"failures": []}))

    report = parity.check_parity(db_conn, project_dir)
    f_drift = next(d for d in report.drifts if d.table == "failures")
    assert f_drift.only_in_db >= 1


def test_parity_covers_decisions(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)

    (sh_dir / "decisions.yaml").write_text(
        yaml.dump({
            "decisions": [
                {"agent": "claude-code", "task": "t1", "decision": "use sqlite", "date": T0}
            ]
        })
    )

    report = parity.check_parity(db_conn, project_dir)
    d_drift = next(d for d in report.drifts if d.table == "decisions")
    assert d_drift.only_in_yaml >= 1


# B2: subtasks nested under parent in YAML are visible to parity
def test_parity_subtask_nested_in_yaml(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)

    # Parent in both; subtask only in DB (mirrors what _sqlite_mirror_orchestrate does)
    tasks_dao.upsert(db_conn, _task("parent"))
    tasks_dao.upsert(db_conn, _task("sub1"))
    (sh_dir / "contract.yaml").write_text(
        yaml.dump({
            "tasks": [
                {"id": "parent", "title": "Parent", "subtasks": [{"id": "sub1", "title": "Sub"}]}
            ]
        })
    )

    report = parity.check_parity(db_conn, project_dir)
    task_drift = next(d for d in report.drifts if d.table == "tasks")
    # sub1 is visible in YAML via subtask flattening — no drift
    assert task_drift.only_in_db == 0
    assert task_drift.only_in_yaml == 0
    assert report.healthy or all(
        d.only_in_db == 0 and d.only_in_yaml == 0 for d in report.drifts
    )


def test_parity_subtask_only_in_db_detected(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)

    # Parent in YAML with NO subtasks listed; subtask upserted to DB only
    tasks_dao.upsert(db_conn, _task("parent"))
    tasks_dao.upsert(db_conn, _task("sub1"))
    (sh_dir / "contract.yaml").write_text(
        yaml.dump({"tasks": [{"id": "parent", "title": "Parent"}]})
    )

    report = parity.check_parity(db_conn, project_dir)
    task_drift = next(d for d in report.drifts if d.table == "tasks")
    assert task_drift.only_in_db == 1  # sub1 is in DB but not in YAML or its subtasks


# B3: heal_parity is idempotent — calling twice does not duplicate ops
def test_heal_parity_is_idempotent(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)

    tasks_dao.upsert(db_conn, _task("t1"))
    tasks_dao.upsert(db_conn, _task("t2"))
    (sh_dir / "contract.yaml").write_text(yaml.dump({"tasks": [{"id": "t1"}]}))

    report = parity.check_parity(db_conn, project_dir)
    first = parity.heal_parity(db_conn, project_dir, report)
    second = parity.heal_parity(db_conn, project_dir, report)

    queue_count = db_conn.execute(
        "SELECT COUNT(*) FROM yaml_sync_queue WHERE status='pending'"
    ).fetchone()[0]
    # Second call should have enqueued 0 new ops
    assert second == 0
    assert queue_count == first


# B4: heal_parity closes only_in_yaml gap by upserting YAML tasks to SQLite
def test_heal_parity_yaml_to_db(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)

    # YAML has t1 and t2; SQLite only has t1 (simulates crash between YAML write and SQLite write)
    tasks_dao.upsert(db_conn, _task("t1"))
    (sh_dir / "contract.yaml").write_text(
        yaml.dump({"tasks": [{"id": "t1"}, {"id": "t2", "title": "T2"}]})
    )

    report = parity.check_parity(db_conn, project_dir)
    task_drift = next(d for d in report.drifts if d.table == "tasks")
    assert task_drift.only_in_yaml == 1

    healed = parity.heal_parity(db_conn, project_dir, report)
    assert healed >= 1

    # t2 should now be in SQLite
    row = db_conn.execute("SELECT id FROM tasks WHERE id='t2'").fetchone()
    assert row is not None


# F6: mismatched field detection
def test_parity_detects_mismatched_fields(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)

    # DB has status=done; YAML still shows todo
    tasks_dao.upsert(db_conn, _task("t1", status="done", title="T1"))
    (sh_dir / "contract.yaml").write_text(
        yaml.dump({"tasks": [{"id": "t1", "status": "todo", "title": "T1"}]})
    )

    report = parity.check_parity(db_conn, project_dir)
    task_drift = next(d for d in report.drifts if d.table == "tasks")
    assert task_drift.mismatched == 1
    assert not report.healthy


# F7: foreign key check included in report
def test_parity_foreign_key_clean(db_conn, tmp_path):
    sh_dir = _setup_sh(tmp_path)
    project_dir = str(tmp_path)
    (sh_dir / "contract.yaml").write_text(yaml.dump({"tasks": []}))

    report = parity.check_parity(db_conn, project_dir)
    assert report.foreign_key_violations == 0
