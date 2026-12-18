"""
Buddy Kernel — State Manager.

Manages the kernel's internal state with crash recovery via
a Write-Ahead Log (WAL). Every persistent mutation follows:

    1. Write to WAL (append-only)
    2. Apply to in-memory state
    3. Acknowledge to caller

On crash recovery:
    1. Load latest snapshot from disk
    2. Replay WAL entries after snapshot
    3. Result: fully reconstructed state

Architecture Reference:
    - Kernel Spec §8: "State Manager"
    - Kernel Spec §8.2: "Write-Ahead Log (WAL)"
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from buddy.logging import get_logger

log = get_logger(__name__)


# ── WAL Entry ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class WALEntry:
    """A single Write-Ahead Log entry."""

    sequence: int
    timestamp: float
    module_name: str
    operation: str  # "set", "delete", "merge"
    key: str
    value: Any
    previous_value: Any = None


# ── State Manager ─────────────────────────────────────────────────────────


class StateManager:
    """
    Manages kernel state with WAL-based crash recovery.

    The state is organized by module namespace. Each module gets its
    own key-space, preventing cross-module state conflicts.

    Thread-safety: Single-threaded asyncio usage only.

    Example::

        state = StateManager(data_dir=Path("./data"))
        state.set("planner", "active_plan", {"goal": "..."})
        plan = state.get("planner", "active_plan")
    """

    def __init__(self, *, data_dir: Path | None = None) -> None:
        self._state: dict[str, dict[str, Any]] = {}
        self._wal: list[WALEntry] = []
        self._sequence = 0
        self._data_dir = data_dir
        self._dirty = False
        self._snapshot_sequence = 0

    # ── Read ──────────────────────────────────────────────────────────

    def get(self, module: str, key: str, default: Any = None) -> Any:
        """Get a value from a module's state."""
        return self._state.get(module, {}).get(key, default)

    def get_module_state(self, module: str) -> dict[str, Any]:
        """Get a copy of all state for a module."""
        return dict(self._state.get(module, {}))

    def has(self, module: str, key: str) -> bool:
        """Check if a key exists in a module's state."""
        return key in self._state.get(module, {})

    # ── Write (WAL-first) ─────────────────────────────────────────────

    def set(self, module: str, key: str, value: Any) -> None:
        """
        Set a value in a module's state.

        The mutation is first written to the WAL, then applied in-memory.
        """
        previous = self.get(module, key)
        entry = self._wal_append(module, "set", key, value, previous)

        if module not in self._state:
            self._state[module] = {}
        self._state[module][key] = value
        self._dirty = True

        log.debug(
            "state.set",
            module=module,
            key=key,
            wal_sequence=entry.sequence,
        )

    def delete(self, module: str, key: str) -> None:
        """Delete a key from a module's state."""
        previous = self.get(module, key)
        if previous is None:
            return

        entry = self._wal_append(module, "delete", key, None, previous)

        self._state.get(module, {}).pop(key, None)
        self._dirty = True

        log.debug(
            "state.delete",
            module=module,
            key=key,
            wal_sequence=entry.sequence,
        )

    def merge(self, module: str, key: str, updates: dict[str, Any]) -> None:
        """
        Merge updates into an existing dict value.

        If the key doesn't exist, it's created with the updates.
        """
        current = self.get(module, key, {})
        if not isinstance(current, dict):
            current = {}

        previous = dict(current)
        merged = {**current, **updates}
        self._wal_append(module, "merge", key, merged, previous)

        if module not in self._state:
            self._state[module] = {}
        self._state[module][key] = merged
        self._dirty = True

    def apply_changes(self, module: str, changes: dict[str, Any]) -> None:
        """Apply a batch of state changes from a ModuleResult."""
        for key, value in changes.items():
            if value is None:
                self.delete(module, key)
            else:
                self.set(module, key, value)

    # ── WAL ───────────────────────────────────────────────────────────

    def _wal_append(
        self,
        module: str,
        operation: str,
        key: str,
        value: Any,
        previous: Any,
    ) -> WALEntry:
        """Append an entry to the Write-Ahead Log."""
        self._sequence += 1
        entry = WALEntry(
            sequence=self._sequence,
            timestamp=time.time(),
            module_name=module,
            operation=operation,
            key=key,
            value=value,
            previous_value=previous,
        )
        self._wal.append(entry)
        return entry

    @property
    def wal_size(self) -> int:
        """Number of WAL entries since last snapshot."""
        return len(self._wal) - self._snapshot_sequence

    @property
    def wal(self) -> list[WALEntry]:
        """Read-only access to the WAL."""
        return list(self._wal)

    # ── Snapshots ─────────────────────────────────────────────────────

    def snapshot(self) -> dict[str, Any]:
        """
        Create a snapshot of the entire state.

        Returns a JSON-serializable dictionary containing all module states
        and the current WAL sequence number.
        """
        snap = {
            "sequence": self._sequence,
            "timestamp": time.time(),
            "modules": {mod: dict(state) for mod, state in self._state.items()},
        }
        self._snapshot_sequence = len(self._wal)
        self._dirty = False

        log.info(
            "state.snapshot_created",
            sequence=self._sequence,
            module_count=len(self._state),
        )
        return snap

    def restore_from_snapshot(self, snap: dict[str, Any]) -> None:
        """
        Restore state from a snapshot.

        Used during warm start or crash recovery.
        """
        self._state = {mod: dict(state) for mod, state in snap.get("modules", {}).items()}
        self._sequence = snap.get("sequence", 0)
        self._dirty = False

        log.info(
            "state.restored_from_snapshot",
            sequence=self._sequence,
            module_count=len(self._state),
        )

    def replay_wal(self, entries: list[WALEntry]) -> int:
        """
        Replay WAL entries on top of current state.

        Used during crash recovery: load snapshot, then replay
        any WAL entries that were written after the snapshot.

        Returns the number of entries replayed.
        """
        replayed = 0
        for entry in entries:
            if entry.sequence <= self._sequence:
                continue  # Already in snapshot

            if entry.operation == "set":
                if entry.module_name not in self._state:
                    self._state[entry.module_name] = {}
                self._state[entry.module_name][entry.key] = entry.value
            elif entry.operation == "delete":
                self._state.get(entry.module_name, {}).pop(entry.key, None)
            elif entry.operation == "merge":
                if entry.module_name not in self._state:
                    self._state[entry.module_name] = {}
                self._state[entry.module_name][entry.key] = entry.value

            self._sequence = entry.sequence
            replayed += 1

        log.info("state.wal_replayed", entries_replayed=replayed)
        return replayed

    # ── Persistence (File-based) ──────────────────────────────────────

    def save_snapshot_to_disk(self) -> Path | None:
        """
        Write the current snapshot to disk.

        Returns the path to the snapshot file, or None if no data_dir is set.
        """
        if self._data_dir is None:
            return None

        self._data_dir.mkdir(parents=True, exist_ok=True)
        snap = self.snapshot()
        path = self._data_dir / "state_snapshot.json"
        path.write_text(json.dumps(snap, default=str), encoding="utf-8")

        log.info("state.saved_to_disk", path=str(path))
        return path

    def load_snapshot_from_disk(self) -> bool:
        """
        Load a snapshot from disk if it exists.

        Returns True if a snapshot was loaded, False otherwise.
        """
        if self._data_dir is None:
            return False

        path = self._data_dir / "state_snapshot.json"
        if not path.exists():
            return False

        snap = json.loads(path.read_text(encoding="utf-8"))
        self.restore_from_snapshot(snap)

        log.info("state.loaded_from_disk", path=str(path))
        return True

    # ── Module State Cleanup ──────────────────────────────────────────

    def clear_module(self, module: str) -> None:
        """Remove all state for a module."""
        self._state.pop(module, None)
        self._dirty = True

    def clear_all(self) -> None:
        """Remove all state. Used during testing or cold start."""
        self._state.clear()
        self._wal.clear()
        self._sequence = 0
        self._snapshot_sequence = 0
        self._dirty = False

    # ── Metrics ───────────────────────────────────────────────────────

    @property
    def metrics(self) -> dict[str, Any]:
        """Return state manager metrics."""
        return {
            "module_count": len(self._state),
            "total_keys": sum(len(s) for s in self._state.values()),
            "wal_size": self.wal_size,
            "wal_total_entries": len(self._wal),
            "sequence": self._sequence,
            "dirty": self._dirty,
        }

    @property
    def is_dirty(self) -> bool:
        """True if state has been modified since last snapshot."""
        return self._dirty
