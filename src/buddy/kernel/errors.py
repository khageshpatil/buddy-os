"""
Buddy Kernel — Exception Hierarchy.

Every kernel error inherits from ``BuddyError``. This ensures that
unrelated exceptions (``ValueError``, ``KeyError``) are never silently
caught by kernel error handlers.

The hierarchy mirrors the kernel's subsystems:

    BuddyError
    ├── KernelError
    │   ├── KernelBootError
    │   ├── KernelShutdownError
    │   └── KernelStateError
    ├── EventError
    │   ├── EventDeliveryError
    │   ├── EventSerializationError
    │   └── DeadLetterError
    ├── ModuleError
    │   ├── ModuleNotFoundError_
    │   ├── ModuleStartError
    │   ├── ModuleCrashError
    │   └── ModuleTimeoutError
    └── SchedulerError
        ├── QueueFullError
        └── BudgetExceededError

Architecture Reference:
    - Kernel Spec §16: "Failure Model"
    - Cognitive Axiom C8: "Degrade gracefully"
"""

from __future__ import annotations

# ── Root ──────────────────────────────────────────────────────────────────


class BuddyError(Exception):
    """Base exception for all Buddy OS errors."""

    def __init__(self, message: str = "", *, details: dict | None = None) -> None:
        self.details = details or {}
        super().__init__(message)


# ── Kernel ────────────────────────────────────────────────────────────────


class KernelError(BuddyError):
    """Errors from the kernel runtime itself."""


class KernelBootError(KernelError):
    """The kernel failed to boot."""


class KernelShutdownError(KernelError):
    """The kernel failed to shut down cleanly."""


class KernelStateError(KernelError):
    """State manager encountered an inconsistency."""


# ── Events ────────────────────────────────────────────────────────────────


class EventError(BuddyError):
    """Errors from the event bus."""


class EventDeliveryError(EventError):
    """An event could not be delivered to its target."""


class EventSerializationError(EventError):
    """An event could not be serialized or deserialized."""


class DeadLetterError(EventError):
    """An event was moved to the dead letter queue."""


# ── Modules ───────────────────────────────────────────────────────────────


class ModuleError(BuddyError):
    """Errors from the module runtime."""


class ModuleNotFoundError_(ModuleError):
    """A referenced module does not exist in the registry.

    Named with trailing underscore to avoid shadowing the builtin.
    """


class ModuleStartError(ModuleError):
    """A module failed to start."""


class ModuleCrashError(ModuleError):
    """A module crashed during event processing."""


class ModuleTimeoutError(ModuleError):
    """A module exceeded its processing deadline."""


# ── Memory ────────────────────────────────────────────────────────────────


class MemoryError_(BuddyError):
    """Base exception for memory engine subsystem errors."""


class WorkingMemoryOverflowError(MemoryError_):
    """Working memory token limit or item capacity exceeded."""


class MemoryNotFoundError(MemoryError_):
    """Requested memory record was not found."""


class MemoryConsolidationError(MemoryError_):
    """Error during memory consolidation or background extraction."""


class MemoryStorageError(MemoryError_):
    """Error persisting or reading from memory backends."""


# ── Scheduler ─────────────────────────────────────────────────────────────


class SchedulerError(BuddyError):
    """Errors from the scheduler."""


class QueueFullError(SchedulerError):
    """A scheduler queue has reached its maximum depth."""


class BudgetExceededError(SchedulerError):
    """A cognitive budget was exceeded."""
