from __future__ import annotations

import yaml

from superharness.engine import parity, tasks_dao
from superharness.engine.tasks_dao import TaskRow

T0 = "2026-01-01T00:00:00Z"


def _task(id, status="todo"):
    return TaskRow(
        id=id, title="T", owner=None, status=status, effort=None,
        project_path=None, development_method=None, acceptance_criteria=[],
        test_types=[], out_of_scope=[], definition_of_done=[],
        context=None, tdd=None, version=1, created_at=T0,
        blocked_by=[],
    )


def test_parity_clean(db_conn, tmp_path):
    sh_dir = tmp_path / ".superharness"
    sh_dir.mkdir(exist_ok=True)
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
    sh_dir = tmp_path / ".superharness"
    sh_dir.mkdir(exist_ok=True)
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
    sh_dir = tmp_path / ".superharness"
    sh_dir.mkdir(exist_ok=True)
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
    sh_dir = tmp_path / ".superharness"
    sh_dir.mkdir(exist_ok=True)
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
