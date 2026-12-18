"""Tests for buddy.kernel.state — State Manager with WAL."""

from __future__ import annotations

from pathlib import Path

import pytest

from buddy.config import get_settings
from buddy.kernel.state import StateManager
from buddy.logging import configure_logging


@pytest.fixture(autouse=True)
def _setup():
    get_settings.cache_clear()
    configure_logging()
    yield
    get_settings.cache_clear()


@pytest.fixture
def state() -> StateManager:
    return StateManager()


# ── Basic Read/Write ──────────────────────────────────────────────────────


class TestReadWrite:
    def test_set_and_get(self, state: StateManager):
        state.set("planner", "active_plan", {"goal": "test"})
        assert state.get("planner", "active_plan") == {"goal": "test"}

    def test_get_default(self, state: StateManager):
        assert state.get("planner", "missing") is None
        assert state.get("planner", "missing", "default") == "default"

    def test_has(self, state: StateManager):
        state.set("planner", "key", "value")
        assert state.has("planner", "key")
        assert not state.has("planner", "other")
        assert not state.has("unknown", "key")

    def test_delete(self, state: StateManager):
        state.set("planner", "key", "value")
        state.delete("planner", "key")
        assert not state.has("planner", "key")

    def test_delete_nonexistent_noop(self, state: StateManager):
        state.delete("planner", "nonexistent")  # No error

    def test_merge(self, state: StateManager):
        state.set("planner", "config", {"a": 1, "b": 2})
        state.merge("planner", "config", {"b": 3, "c": 4})
        assert state.get("planner", "config") == {"a": 1, "b": 3, "c": 4}

    def test_merge_creates_if_missing(self, state: StateManager):
        state.merge("planner", "new_key", {"x": 1})
        assert state.get("planner", "new_key") == {"x": 1}

    def test_get_module_state(self, state: StateManager):
        state.set("planner", "a", 1)
        state.set("planner", "b", 2)
        ms = state.get_module_state("planner")
        assert ms == {"a": 1, "b": 2}
        # Should be a copy
        ms["a"] = 999
        assert state.get("planner", "a") == 1

    def test_apply_changes(self, state: StateManager):
        state.set("mod", "keep", "old")
        state.apply_changes("mod", {"keep": "new", "add": "added", "del": None})
        assert state.get("mod", "keep") == "new"
        assert state.get("mod", "add") == "added"


# ── WAL ───────────────────────────────────────────────────────────────────


class TestWAL:
    def test_wal_records_mutations(self, state: StateManager):
        state.set("mod", "k1", "v1")
        state.set("mod", "k2", "v2")
        state.delete("mod", "k1")

        assert len(state.wal) == 3
        assert state.wal[0].operation == "set"
        assert state.wal[2].operation == "delete"

    def test_wal_preserves_previous_value(self, state: StateManager):
        state.set("mod", "k", "v1")
        state.set("mod", "k", "v2")
        assert state.wal[1].previous_value == "v1"

    def test_wal_sequence_monotonic(self, state: StateManager):
        state.set("a", "k", 1)
        state.set("b", "k", 2)
        state.set("c", "k", 3)
        seqs = [e.sequence for e in state.wal]
        assert seqs == [1, 2, 3]


# ── Snapshots ─────────────────────────────────────────────────────────────


class TestSnapshots:
    def test_snapshot_and_restore(self, state: StateManager):
        state.set("planner", "plan", {"step": 1})
        state.set("memory", "context", "test")

        snap = state.snapshot()
        assert snap["modules"]["planner"]["plan"] == {"step": 1}
        assert snap["modules"]["memory"]["context"] == "test"

        # Restore into a new manager
        new_state = StateManager()
        new_state.restore_from_snapshot(snap)
        assert new_state.get("planner", "plan") == {"step": 1}
        assert new_state.get("memory", "context") == "test"

    def test_dirty_tracking(self, state: StateManager):
        assert not state.is_dirty
        state.set("mod", "k", "v")
        assert state.is_dirty
        state.snapshot()
        assert not state.is_dirty


# ── WAL Replay ────────────────────────────────────────────────────────────


class TestWALReplay:
    def test_replay_after_snapshot(self, state: StateManager):
        """Simulate crash recovery: snapshot + WAL replay."""
        state.set("mod", "k1", "v1")
        snap = state.snapshot()

        # More mutations after snapshot (these would be in the WAL on disk)
        state.set("mod", "k2", "v2")
        state.set("mod", "k1", "v1_updated")
        wal_entries = state.wal

        # New manager: restore from snapshot, replay WAL
        recovered = StateManager()
        recovered.restore_from_snapshot(snap)
        assert recovered.get("mod", "k1") == "v1"  # Pre-replay
        assert recovered.get("mod", "k2") is None

        replayed = recovered.replay_wal(wal_entries)
        assert replayed == 2  # Only entries after snapshot sequence
        assert recovered.get("mod", "k1") == "v1_updated"
        assert recovered.get("mod", "k2") == "v2"


# ── File Persistence ─────────────────────────────────────────────────────


class TestPersistence:
    def test_save_and_load(self, tmp_path: Path):
        state = StateManager(data_dir=tmp_path)
        state.set("planner", "plan", {"goal": "test"})

        path = state.save_snapshot_to_disk()
        assert path is not None
        assert path.exists()

        # Load into new manager
        new_state = StateManager(data_dir=tmp_path)
        loaded = new_state.load_snapshot_from_disk()
        assert loaded is True
        assert new_state.get("planner", "plan") == {"goal": "test"}

    def test_load_no_file(self, tmp_path: Path):
        state = StateManager(data_dir=tmp_path)
        assert state.load_snapshot_from_disk() is False

    def test_no_data_dir(self):
        state = StateManager()
        assert state.save_snapshot_to_disk() is None
        assert state.load_snapshot_from_disk() is False


# ── Cleanup ───────────────────────────────────────────────────────────────


class TestCleanup:
    def test_clear_module(self, state: StateManager):
        state.set("mod", "k1", "v1")
        state.set("mod", "k2", "v2")
        state.clear_module("mod")
        assert state.get("mod", "k1") is None

    def test_clear_all(self, state: StateManager):
        state.set("a", "k", 1)
        state.set("b", "k", 2)
        state.clear_all()
        assert state.metrics["module_count"] == 0
        assert state.metrics["wal_total_entries"] == 0


# ── Metrics ───────────────────────────────────────────────────────────────


class TestMetrics:
    def test_metrics(self, state: StateManager):
        state.set("a", "k1", 1)
        state.set("a", "k2", 2)
        state.set("b", "k1", 3)

        m = state.metrics
        assert m["module_count"] == 2
        assert m["total_keys"] == 3
        assert m["wal_total_entries"] == 3
        assert m["sequence"] == 3
