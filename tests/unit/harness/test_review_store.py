"""Tests for ReviewStore."""
import os
import tempfile

import pytest

from superharness.harness.review_store import OwnerStats, ReviewStore


@pytest.fixture
def store(tmp_path):
    return ReviewStore(str(tmp_path / "reviews.db"))


def test_empty_store_returns_zero_stats(store):
    stats = store.stats("claude-code")
    assert isinstance(stats, OwnerStats)
    assert stats.task_count == 0
    assert stats.avg_score == 0.0
    assert stats.fail_rate == 0.0


def test_record_and_query_single_outcome(store):
    store.record("claude-code", "refactor", 300.0, 4.5, failed=False)
    stats = store.stats("claude-code")
    assert stats.task_count == 1
    assert stats.avg_score == pytest.approx(4.5)
    assert stats.avg_duration_s == pytest.approx(300.0)
    assert stats.fail_rate == pytest.approx(0.0)


def test_fail_rate_computed_correctly(store):
    store.record("claude-code", "refactor", 120.0, 3.0, failed=False)
    store.record("claude-code", "refactor", 90.0, 0.0, failed=True)
    stats = store.stats("claude-code")
    assert stats.task_count == 2
    assert stats.fail_rate == pytest.approx(0.5)


def test_stats_isolated_per_owner(store):
    store.record("claude-code", "refactor", 100.0, 4.0, failed=False)
    store.record("codex-cli", "refactor", 80.0, 3.5, failed=False)
    assert store.stats("claude-code").task_count == 1
    assert store.stats("codex-cli").task_count == 1


def test_persists_across_instantiations(tmp_path):
    db = str(tmp_path / "r.db")
    s1 = ReviewStore(db)
    s1.record("claude-code", "fix", 60.0, 5.0, failed=False)
    s2 = ReviewStore(db)
    assert s2.stats("claude-code").task_count == 1
