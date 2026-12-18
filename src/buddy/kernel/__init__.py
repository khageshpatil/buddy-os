"""
Buddy Kernel — Runtime execution engine.

The Kernel is the operating-system layer of Buddy. It is responsible for:

- Booting and shutting down all subsystems in a defined order
- Managing the lifecycle of every KernelModule
- Scheduling cognitive and IO tasks across a multi-level priority queue
- Maintaining internal state with Write-Ahead Log (WAL) for crash recovery
- Enforcing cognitive budgets (token limits, wall-clock time)

The Kernel makes NO cognitive decisions. It is a pure runtime.

Public API — import directly from submodules::

    from buddy.kernel.executive import ExecutiveController
    from buddy.kernel.module import KernelModule, BaseModule, ModuleState
    from buddy.kernel.scheduler import Scheduler
    from buddy.kernel.state import StateManager
    from buddy.kernel.errors import BuddyError, KernelError

References:
    - docs/architecture/kernel-specification.md
"""

# Only import the errors eagerly — they have no cross-package deps.
# Executive, module, scheduler, state must be imported directly
# from their submodules to avoid the circular import:
#   events.bus → kernel.errors → kernel.__init__ → kernel.executive → events.bus
from buddy.kernel.errors import (
    BuddyError,
    BudgetExceededError,
    DeadLetterError,
    EventDeliveryError,
    EventError,
    EventSerializationError,
    KernelBootError,
    KernelError,
    KernelShutdownError,
    KernelStateError,
    MemoryConsolidationError,
    MemoryError_,
    MemoryNotFoundError,
    MemoryStorageError,
    ModuleCrashError,
    ModuleError,
    ModuleNotFoundError_,
    ModuleStartError,
    ModuleTimeoutError,
    QueueFullError,
    SchedulerError,
    WorkingMemoryOverflowError,
)

__all__ = [
    # Errors (eagerly available)
    "BuddyError",
    "BudgetExceededError",
    "DeadLetterError",
    "EventDeliveryError",
    "EventError",
    "EventSerializationError",
    "KernelBootError",
    "KernelError",
    "KernelShutdownError",
    "KernelStateError",
    "MemoryConsolidationError",
    "MemoryError_",
    "MemoryNotFoundError",
    "MemoryStorageError",
    "ModuleCrashError",
    "ModuleError",
    "ModuleNotFoundError_",
    "ModuleStartError",
    "ModuleTimeoutError",
    "QueueFullError",
    "SchedulerError",
    "WorkingMemoryOverflowError",
]
