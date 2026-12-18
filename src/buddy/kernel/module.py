"""
Buddy Kernel — Module Protocol and Lifecycle.

Every component in Buddy OS is a KernelModule. This module defines:

- ``ModuleState``: The lifecycle state machine (Kernel Spec §7.3)
- ``HealthStatus``: Health check result
- ``ModuleInfo``: Static identity metadata
- ``ModuleResult``: Return type from event handling
- ``KernelModule``: The protocol every module must implement (Kernel Spec §7.2)
- ``BaseModule``: Convenience base class with lifecycle management

Architecture Reference:
    - Kernel Spec §7: "Module Runtime"
    - Kernel Spec §7.2: "Module Interface Contract"
    - Kernel Spec §7.3: "Module Lifecycle State Machine"
    - Kernel Spec §7.5: "Supervisor Strategy"
"""

from __future__ import annotations

import enum
import time
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from buddy.events.types import Event

# ── Module State Machine ──────────────────────────────────────────────────


class ModuleState(str, enum.Enum):
    """
    Lifecycle states for a kernel module (Kernel Spec §7.3).

    State transitions::

        Registered → Starting → Running → Stopping → Stopped
                          ↓         ↓   ↗       ↑
                        Failed   Crashed      Degraded
                          ↓         ↓            ↑
                        Restarting ←┘        Running
    """

    REGISTERED = "registered"
    STARTING = "starting"
    RUNNING = "running"
    DEGRADED = "degraded"
    STOPPING = "stopping"
    STOPPED = "stopped"
    CRASHED = "crashed"
    FAILED = "failed"
    RESTARTING = "restarting"


# Valid state transitions (from → set of allowed destinations)
VALID_TRANSITIONS: dict[ModuleState, frozenset[ModuleState]] = {
    ModuleState.REGISTERED: frozenset({ModuleState.STARTING}),
    ModuleState.STARTING: frozenset({ModuleState.RUNNING, ModuleState.FAILED}),
    ModuleState.RUNNING: frozenset(
        {
            ModuleState.DEGRADED,
            ModuleState.STOPPING,
            ModuleState.CRASHED,
        }
    ),
    ModuleState.DEGRADED: frozenset(
        {
            ModuleState.RUNNING,
            ModuleState.STOPPING,
            ModuleState.CRASHED,
        }
    ),
    ModuleState.STOPPING: frozenset({ModuleState.STOPPED}),
    ModuleState.STOPPED: frozenset(),  # terminal
    ModuleState.CRASHED: frozenset({ModuleState.RESTARTING}),
    ModuleState.FAILED: frozenset({ModuleState.RESTARTING}),
    ModuleState.RESTARTING: frozenset({ModuleState.STARTING}),
}


def is_valid_transition(from_state: ModuleState, to_state: ModuleState) -> bool:
    """Check if a state transition is allowed."""
    return to_state in VALID_TRANSITIONS.get(from_state, frozenset())


# ── Health Status ─────────────────────────────────────────────────────────


class HealthCheck(str, enum.Enum):
    """Result of a module health check."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


@dataclass(frozen=True)
class HealthStatus:
    """Health check result with optional details."""

    status: HealthCheck
    message: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def healthy(cls, message: str = "OK") -> HealthStatus:
        return cls(status=HealthCheck.HEALTHY, message=message)

    @classmethod
    def degraded(cls, message: str, **details: Any) -> HealthStatus:
        return cls(status=HealthCheck.DEGRADED, message=message, details=details)

    @classmethod
    def unhealthy(cls, message: str, **details: Any) -> HealthStatus:
        return cls(status=HealthCheck.UNHEALTHY, message=message, details=details)


# ── Module Result ─────────────────────────────────────────────────────────


@dataclass
class ModuleResult:
    """
    Return type from ``KernelModule.handle(event)``.

    Contains emitted events, state changes, and optional response data.
    The Executive Controller uses these to publish follow-up events
    and apply state mutations.
    """

    events: list[Event] = field(default_factory=list)
    state_changes: dict[str, Any] = field(default_factory=dict)
    data: Any = None
    success: bool = True
    error: str | None = None


# ── Module Info ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ModuleInfo:
    """Static identity metadata for a module."""

    name: str
    version: str
    description: str = ""
    dependencies: tuple[str, ...] = ()
    subscriptions: tuple[str, ...] = ()


# ── Supervisor Config ─────────────────────────────────────────────────────


@dataclass(frozen=True)
class SupervisorConfig:
    """
    Supervisor restart policy for a module (Kernel Spec §7.5).

    Defaults match the spec: max 5 restarts within 60 seconds,
    exponential backoff starting at 1 second.
    """

    max_restarts: int = 5
    restart_window_seconds: float = 60.0
    backoff_base_seconds: float = 1.0
    backoff_max_seconds: float = 16.0


# ── Supervisor State (mutable tracker) ────────────────────────────────────


class SupervisorState:
    """
    Tracks restart history for a single module.

    Used by the module runtime to enforce the restart policy.
    """

    def __init__(self, config: SupervisorConfig | None = None) -> None:
        self.config = config or SupervisorConfig()
        self._restart_times: list[float] = []
        self._consecutive_failures = 0

    @property
    def restart_count(self) -> int:
        """Total restarts within the current window."""
        cutoff = time.monotonic() - self.config.restart_window_seconds
        self._restart_times = [t for t in self._restart_times if t > cutoff]
        return len(self._restart_times)

    def record_restart(self) -> None:
        """Record a restart event."""
        self._restart_times.append(time.monotonic())
        self._consecutive_failures += 1

    def record_success(self) -> None:
        """Record that the module started successfully (resets consecutive count)."""
        self._consecutive_failures = 0

    @property
    def should_restart(self) -> bool:
        """True if the module can be restarted under the supervisor policy."""
        return self.restart_count < self.config.max_restarts

    @property
    def backoff_seconds(self) -> float:
        """Compute exponential backoff delay for the next restart."""
        delay = self.config.backoff_base_seconds * (2 ** (self._consecutive_failures - 1))
        return min(delay, self.config.backoff_max_seconds)


# ── KernelModule Protocol ─────────────────────────────────────────────────


@runtime_checkable
class KernelModule(Protocol):
    """
    The contract every kernel module must implement (Kernel Spec §7.2).

    All modules are managed by the kernel as supervised actors.
    They communicate only through the Event Bus (no direct references).
    """

    @property
    def info(self) -> ModuleInfo:
        """Static identity metadata."""
        ...

    async def init(self, config: dict[str, Any]) -> None:
        """
        Called once at startup. Allocate resources, validate config.

        Raise ``ModuleStartError`` on failure.
        """
        ...

    async def start(self) -> None:
        """
        Begin processing events. Called after ``init()``.

        Raise ``ModuleStartError`` on failure.
        """
        ...

    async def stop(self) -> None:
        """
        Graceful shutdown. Release resources, flush state.

        Must complete within 2 seconds (Kernel Spec §3.3).
        """
        ...

    async def health(self) -> HealthStatus:
        """
        Periodic health check.

        Return ``HealthStatus.healthy()``, ``HealthStatus.degraded()``,
        or ``HealthStatus.unhealthy()`` based on current state.
        """
        ...

    async def handle(self, event: Event) -> ModuleResult:
        """
        Process a single event. This is the core work method.

        Return a ``ModuleResult`` with emitted events and state changes.
        """
        ...

    def checkpoint(self) -> dict[str, Any]:
        """
        Serialize current state for persistence / crash recovery.

        Returns a JSON-serializable dictionary.
        """
        ...

    def restore(self, snapshot: dict[str, Any]) -> None:
        """
        Restore state from a checkpoint snapshot.

        Called during crash recovery or warm start.
        """
        ...


# ── Base Module (Convenience) ─────────────────────────────────────────────


class BaseModule:
    """
    Convenience base class implementing ``KernelModule`` with defaults.

    Subclass this and override ``handle()`` at minimum. The lifecycle
    methods (``init``, ``start``, ``stop``, ``health``) have sensible
    no-op defaults.

    Example::

        class MyModule(BaseModule):
            def __init__(self):
                super().__init__(ModuleInfo(
                    name="my_module",
                    version="0.1.0",
                    subscriptions=("USER_INPUT.*",),
                ))

            async def handle(self, event: Event) -> ModuleResult:
                return ModuleResult(data=f"Handled {event.type}")
    """

    def __init__(self, module_info: ModuleInfo) -> None:
        self._info = module_info
        self._state: dict[str, Any] = {}

    @property
    def info(self) -> ModuleInfo:
        return self._info

    async def init(self, config: dict[str, Any]) -> None:
        """Default init — no-op."""

    async def start(self) -> None:
        """Default start — no-op."""

    async def stop(self) -> None:
        """Default stop — no-op."""

    async def health(self) -> HealthStatus:
        """Default health — always healthy."""
        return HealthStatus.healthy()

    async def handle(self, event: Event) -> ModuleResult:
        """Override this in subclasses."""
        return ModuleResult()

    def checkpoint(self) -> dict[str, Any]:
        """Default checkpoint — return internal state dict."""
        return dict(self._state)

    def restore(self, snapshot: dict[str, Any]) -> None:
        """Default restore — replace internal state dict."""
        self._state = dict(snapshot)
