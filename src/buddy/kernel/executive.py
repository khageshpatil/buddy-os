"""
Buddy Kernel — Executive Controller.

The Executive Controller is the central coordinator of the kernel. It:

1. Manages the 5-phase boot sequence
2. Runs the executive event loop (scheduler → dispatch → handle results)
3. Manages module registry and lifecycle (register, start, stop, restart)
4. Enforces cognitive budgets
5. Executes graceful shutdown

> The Executive Controller is NOT a God Object. It does NOT make
> decisions. It ROUTES events to the modules that decide.
> Think of it as the CPU dispatcher in an OS kernel.

Architecture Reference:
    - Kernel Spec §3: "Lifecycle"
    - Kernel Spec §4: "Executive Controller"
    - Kernel Spec §4.3: "The Executive Cycle"
    - Kernel Spec §4.4: "Cognitive Budget"
    - Kernel Spec §7.5: "Supervisor Strategy"
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from buddy.config import Settings, get_settings
from buddy.events.bus import InMemoryEventBus
from buddy.events.types import Event, EventType
from buddy.kernel.errors import (
    KernelBootError,
)
from buddy.kernel.module import (
    HealthCheck,
    HealthStatus,
    KernelModule,
    ModuleState,
    SupervisorState,
    is_valid_transition,
)
from buddy.kernel.scheduler import Scheduler
from buddy.kernel.state import StateManager
from buddy.logging import get_logger

log = get_logger(__name__)


# ── Kernel State ──────────────────────────────────────────────────────────


class KernelState(str):
    """Top-level kernel states."""

    CREATED = "created"
    BOOTING = "booting"
    READY = "ready"
    DEGRADED = "degraded"
    SHUTTING_DOWN = "shutting_down"
    STOPPED = "stopped"


# ── Cognitive Budget (Kernel Spec §4.4) ───────────────────────────────────


@dataclass
class CognitiveBudget:
    """Tracks resource consumption for a single interaction cycle."""

    max_llm_calls: int = 10
    max_tool_calls: int = 20
    max_wall_clock_seconds: float = 60.0
    max_replans: int = 3

    # Counters
    llm_calls: int = 0
    tool_calls: int = 0
    replans: int = 0
    start_time: float = field(default_factory=time.monotonic)

    @property
    def is_exceeded(self) -> bool:
        """True if any budget limit has been exceeded."""
        elapsed = time.monotonic() - self.start_time
        return (
            self.llm_calls >= self.max_llm_calls
            or self.tool_calls >= self.max_tool_calls
            or elapsed >= self.max_wall_clock_seconds
            or self.replans >= self.max_replans
        )

    @property
    def elapsed_seconds(self) -> float:
        return time.monotonic() - self.start_time

    def reset(self) -> None:
        """Reset all counters for a new cycle."""
        self.llm_calls = 0
        self.tool_calls = 0
        self.replans = 0
        self.start_time = time.monotonic()


# ── Managed Module (Internal Registry Entry) ──────────────────────────────


@dataclass
class ManagedModule:
    """Internal registry entry wrapping a KernelModule with kernel metadata."""

    module: KernelModule
    state: ModuleState = ModuleState.REGISTERED
    supervisor: SupervisorState = field(default_factory=SupervisorState)
    events_handled: int = 0
    last_health_check: HealthStatus = field(default_factory=HealthStatus.healthy)

    @property
    def name(self) -> str:
        return self.module.info.name

    def transition_to(self, new_state: ModuleState) -> None:
        """Validate and apply a state transition."""
        if not is_valid_transition(self.state, new_state):
            log.error(
                "module.invalid_transition",
                module=self.name,
                from_state=self.state.value,
                to_state=new_state.value,
            )
            return
        old = self.state
        self.state = new_state
        log.info(
            "module.state_changed",
            module=self.name,
            from_state=old.value,
            to_state=new_state.value,
        )


# ── Executive Controller ─────────────────────────────────────────────────


class ExecutiveController:
    """
    The central coordinator of the Buddy OS kernel.

    Manages the event loop, module lifecycle, and kernel boot/shutdown.
    Designed for single-threaded asyncio — one event loop, one controller.

    Usage::

        exec = ExecutiveController()
        exec.register_module(my_module)
        await exec.boot()
        await exec.run()          # blocks until shutdown
        await exec.shutdown()
    """

    def __init__(
        self,
        *,
        event_bus: InMemoryEventBus | None = None,
        scheduler: Scheduler | None = None,
        state_manager: StateManager | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._bus = event_bus or InMemoryEventBus()
        self._scheduler = scheduler or Scheduler()
        self._state = state_manager or StateManager()
        self._modules: dict[str, ManagedModule] = {}
        self._kernel_state = KernelState.CREATED
        self._running = False
        self._loop_task: asyncio.Task | None = None  # type: ignore[type-arg]
        self._budget = CognitiveBudget()
        self._boot_time: float | None = None

        # Metrics
        self._events_processed = 0
        self._errors_count = 0

    # ── Properties ────────────────────────────────────────────────────

    @property
    def kernel_state(self) -> str:
        return self._kernel_state

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def event_bus(self) -> InMemoryEventBus:
        return self._bus

    @property
    def scheduler(self) -> Scheduler:
        return self._scheduler

    @property
    def state_manager(self) -> StateManager:
        return self._state

    @property
    def uptime_seconds(self) -> float:
        if self._boot_time is None:
            return 0.0
        return time.monotonic() - self._boot_time

    # ── Module Registry ───────────────────────────────────────────────

    def register_module(self, module: KernelModule) -> None:
        """
        Register a module with the kernel.

        Must be called before ``boot()``. Modules are started in
        dependency order during boot.
        """
        name = module.info.name
        if name in self._modules:
            log.warning("module.already_registered", module=name)
            return

        self._modules[name] = ManagedModule(module=module)
        log.info(
            "module.registered",
            module=name,
            version=module.info.version,
            subscriptions=module.info.subscriptions,
        )

    def get_module(self, name: str) -> ManagedModule | None:
        """Get a managed module by name."""
        return self._modules.get(name)

    @property
    def module_names(self) -> list[str]:
        return list(self._modules.keys())

    # ── Boot Sequence (Kernel Spec §3.1) ──────────────────────────────

    async def boot(self) -> None:
        """
        Execute the 5-phase boot sequence.

        Phase 0: Configuration validation
        Phase 1: Core kernel init (bus, state, scheduler — already injected)
        Phase 2: State recovery (load snapshot / replay WAL)
        Phase 3: Module startup (in dependency order)
        Phase 4-5: Deferred to ``run()``

        Raises:
            KernelBootError: If boot fails.
        """
        if self._kernel_state != KernelState.CREATED:
            raise KernelBootError("Kernel already booted or in invalid state")

        self._kernel_state = KernelState.BOOTING
        boot_start = time.monotonic()

        log.info("kernel.boot_starting")
        await self._bus.publish(
            Event.create(
                EventType.KERNEL_BOOTING,
                source="kernel.executive",
            )
        )

        try:
            # Phase 0: Configuration — already validated by pydantic
            log.info("kernel.boot_phase", phase=0, description="Configuration validated")

            # Phase 1: Core kernel components — already injected via __init__
            log.info("kernel.boot_phase", phase=1, description="Core kernel initialized")

            # Phase 2: State recovery
            loaded = self._state.load_snapshot_from_disk()
            if loaded:
                log.info("kernel.boot_phase", phase=2, description="Warm start from snapshot")
            else:
                log.info("kernel.boot_phase", phase=2, description="Cold start (no snapshot)")

            # Phase 3: Module startup
            await self._start_modules()

            # Determine kernel readiness
            all_healthy = all(m.state == ModuleState.RUNNING for m in self._modules.values())
            if all_healthy or len(self._modules) == 0:
                self._kernel_state = KernelState.READY
            else:
                self._kernel_state = KernelState.DEGRADED
                log.warning(
                    "kernel.degraded_start",
                    failed_modules=[
                        m.name for m in self._modules.values() if m.state != ModuleState.RUNNING
                    ],
                )

            self._boot_time = time.monotonic()
            boot_duration = time.monotonic() - boot_start

            await self._bus.publish(
                Event.create(
                    EventType.KERNEL_READY
                    if self._kernel_state == KernelState.READY
                    else EventType.KERNEL_DEGRADED,
                    source="kernel.executive",
                    payload={"boot_duration_ms": round(boot_duration * 1000, 1)},
                )
            )

            log.info(
                "kernel.boot_complete",
                state=self._kernel_state,
                duration_ms=round(boot_duration * 1000, 1),
                modules_running=sum(
                    1 for m in self._modules.values() if m.state == ModuleState.RUNNING
                ),
            )

        except Exception as e:
            self._kernel_state = KernelState.STOPPED
            raise KernelBootError(f"Boot failed: {e}") from e

    async def _start_modules(self) -> None:
        """Start all modules in dependency order."""
        order = self._resolve_startup_order()

        for name in order:
            managed = self._modules[name]
            try:
                managed.transition_to(ModuleState.STARTING)

                # Init
                await managed.module.init({})

                # Start
                await managed.module.start()

                # Health check
                health = await managed.module.health()
                managed.last_health_check = health

                if health.status == HealthCheck.HEALTHY:
                    managed.transition_to(ModuleState.RUNNING)
                    managed.supervisor.record_success()
                else:
                    managed.transition_to(ModuleState.FAILED)
                    log.error(
                        "module.start_unhealthy",
                        module=name,
                        health=health.message,
                    )

                # Register event subscriptions
                self._register_subscriptions(managed)

                await self._bus.publish(
                    Event.create(
                        EventType.SYSTEM_MODULE_STARTED,
                        source="kernel.executive",
                        payload={"module": name},
                    )
                )

            except Exception as e:
                managed.transition_to(ModuleState.FAILED)
                log.exception("module.start_failed", module=name)
                await self._bus.publish(
                    Event.create(
                        EventType.SYSTEM_MODULE_CRASHED,
                        source="kernel.executive",
                        payload={"module": name, "error": str(e)},
                    )
                )

    def _register_subscriptions(self, managed: ManagedModule) -> None:
        """Wire a module's subscriptions to the event bus."""
        for pattern in managed.module.info.subscriptions:
            self._bus.subscribe(
                pattern,
                self._make_module_handler(managed),
                subscriber_id=managed.name,
            )

    def _make_module_handler(self, managed: ManagedModule):
        """Create an event handler closure for a managed module."""

        async def handler(event: Event) -> None:
            await self._dispatch_to_module(managed, event)

        return handler

    def _resolve_startup_order(self) -> list[str]:
        """
        Topological sort of modules by dependency order.

        Simple DFS-based implementation. Raises on cycles.
        """
        visited: set[str] = set()
        order: list[str] = []

        def visit(name: str, path: set[str]) -> None:
            if name in visited:
                return
            if name in path:
                raise KernelBootError(f"Circular dependency detected: {' → '.join(path)} → {name}")

            path.add(name)
            managed = self._modules.get(name)
            if managed:
                for dep in managed.module.info.dependencies:
                    if dep in self._modules:
                        visit(dep, path)
            path.discard(name)
            visited.add(name)
            order.append(name)

        for name in self._modules:
            visit(name, set())

        return order

    # ── Executive Loop (Kernel Spec §4.3) ─────────────────────────────

    async def run(self, *, max_idle_seconds: float | None = None) -> None:
        """
        Run the executive event processing loop.

        This blocks until ``shutdown()`` is called or the kernel stops.

        Args:
            max_idle_seconds: If set, stop after this many seconds of idle.
                              Useful for testing.
        """
        if self._kernel_state not in (KernelState.READY, KernelState.DEGRADED):
            raise KernelBootError("Cannot run — kernel not booted")

        self._running = True
        idle_since: float | None = None

        log.info("kernel.executive_loop_started")

        try:
            while self._running:
                # 1. Get next work item from scheduler
                work = self._scheduler.next()

                if work is None:
                    # Idle — no work to do
                    if max_idle_seconds is not None:
                        if idle_since is None:
                            idle_since = time.monotonic()
                        elif time.monotonic() - idle_since > max_idle_seconds:
                            log.info("kernel.idle_timeout", seconds=max_idle_seconds)
                            break
                    await asyncio.sleep(0.01)  # Yield to event loop
                    continue

                idle_since = None

                # 2. Route the event to subscribers via the bus
                await self._bus.publish(work.event)
                self._events_processed += 1

        except asyncio.CancelledError:
            log.info("kernel.executive_loop_cancelled")
        except Exception:
            log.exception("kernel.executive_loop_error")
            self._errors_count += 1
        finally:
            self._running = False

    # ── Module Dispatch ───────────────────────────────────────────────

    async def _dispatch_to_module(
        self,
        managed: ManagedModule,
        event: Event,
    ) -> None:
        """
        Dispatch an event to a specific module with timeout and error handling.

        This is called by the event bus handler closure when an event
        matches a module's subscription pattern.
        """
        if managed.state not in (ModuleState.RUNNING, ModuleState.DEGRADED):
            log.warning(
                "module.dispatch_skipped",
                module=managed.name,
                state=managed.state.value,
                event_type=event.type.value,
            )
            return

        timeout = self._settings.buddy_kernel_context_switch_timeout_ms / 1000.0

        try:
            result = await asyncio.wait_for(
                managed.module.handle(event),
                timeout=max(timeout, 5.0),  # At least 5 seconds
            )
            managed.events_handled += 1

            # Handle result: publish emitted events
            if result.events:
                for emitted in result.events:
                    self._scheduler.enqueue(emitted)

            # Handle result: apply state changes
            if result.state_changes:
                self._state.apply_changes(managed.name, result.state_changes)

            if not result.success:
                log.warning(
                    "module.handle_error",
                    module=managed.name,
                    error=result.error,
                    event_type=event.type.value,
                )

        except asyncio.TimeoutError:
            log.error(
                "module.handle_timeout",
                module=managed.name,
                event_type=event.type.value,
                timeout_seconds=timeout,
            )
            self._errors_count += 1

        except Exception:
            log.exception(
                "module.handle_crash",
                module=managed.name,
                event_type=event.type.value,
            )
            self._errors_count += 1
            await self._handle_module_crash(managed)

    async def _handle_module_crash(self, managed: ManagedModule) -> None:
        """Handle a module crash with supervisor restart logic."""
        managed.transition_to(ModuleState.CRASHED)
        managed.supervisor.record_restart()

        await self._bus.publish(
            Event.create(
                EventType.SYSTEM_MODULE_CRASHED,
                source="kernel.executive",
                payload={"module": managed.name},
            )
        )

        if managed.supervisor.should_restart:
            backoff = managed.supervisor.backoff_seconds
            log.info(
                "module.restarting",
                module=managed.name,
                backoff_seconds=backoff,
                restart_count=managed.supervisor.restart_count,
            )

            managed.transition_to(ModuleState.RESTARTING)
            await asyncio.sleep(backoff)

            try:
                managed.transition_to(ModuleState.STARTING)
                await managed.module.init({})
                await managed.module.start()
                managed.transition_to(ModuleState.RUNNING)
                managed.supervisor.record_success()
                log.info("module.restarted", module=managed.name)
            except Exception:
                managed.transition_to(ModuleState.FAILED)
                log.exception("module.restart_failed", module=managed.name)
        else:
            managed.transition_to(ModuleState.RESTARTING)
            managed.state = ModuleState.FAILED  # Direct set — exhausted restarts
            log.error(
                "module.permanently_failed",
                module=managed.name,
                restart_count=managed.supervisor.restart_count,
            )

    # ── Health Checks ─────────────────────────────────────────────────

    async def check_module_health(self, name: str) -> HealthStatus | None:
        """Run a health check on a specific module."""
        managed = self._modules.get(name)
        if not managed or managed.state != ModuleState.RUNNING:
            return None

        try:
            health = await managed.module.health()
            managed.last_health_check = health

            if health.status in (HealthCheck.UNHEALTHY, HealthCheck.DEGRADED):
                managed.transition_to(ModuleState.DEGRADED)
            elif health.status == HealthCheck.HEALTHY and managed.state == ModuleState.DEGRADED:
                managed.transition_to(ModuleState.RUNNING)

            return health
        except Exception:
            log.exception("module.health_check_failed", module=name)
            return HealthStatus.unhealthy("Health check threw exception")

    async def check_all_health(self) -> dict[str, HealthStatus]:
        """Run health checks on all running modules."""
        results: dict[str, HealthStatus] = {}
        for name, managed in self._modules.items():
            if managed.state in (ModuleState.RUNNING, ModuleState.DEGRADED):
                health = await self.check_module_health(name)
                if health:
                    results[name] = health
        return results

    # ── Shutdown (Kernel Spec §3.3) ───────────────────────────────────

    async def shutdown(self, reason: str = "requested") -> None:
        """
        Execute the graceful shutdown protocol.

        1. Stop accepting new events
        2. Emit KERNEL_SHUTTING_DOWN
        3. Stop all modules in reverse dependency order
        4. Flush state to disk
        5. Record clean shutdown marker
        """
        if self._kernel_state == KernelState.STOPPED:
            return

        self._kernel_state = KernelState.SHUTTING_DOWN
        self._running = False

        log.info("kernel.shutdown_starting", reason=reason)

        await self._bus.publish(
            Event.create(
                EventType.KERNEL_SHUTTING_DOWN,
                source="kernel.executive",
                payload={"reason": reason},
            )
        )

        # Cancel the loop task if running
        if self._loop_task and not self._loop_task.done():
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass

        # Stop modules in reverse dependency order
        order = self._resolve_startup_order()
        for name in reversed(order):
            managed = self._modules[name]
            if managed.state in (ModuleState.RUNNING, ModuleState.DEGRADED):
                try:
                    managed.transition_to(ModuleState.STOPPING)
                    await asyncio.wait_for(managed.module.stop(), timeout=2.0)
                    managed.transition_to(ModuleState.STOPPED)

                    # Unsubscribe from bus
                    self._bus.unsubscribe_all(managed.name)

                    await self._bus.publish(
                        Event.create(
                            EventType.SYSTEM_MODULE_STOPPED,
                            source="kernel.executive",
                            payload={"module": name},
                        )
                    )

                except asyncio.TimeoutError:
                    log.warning("module.stop_timeout", module=name)
                    managed.state = ModuleState.STOPPED
                except Exception:
                    log.exception("module.stop_error", module=name)
                    managed.state = ModuleState.STOPPED

        # Flush state
        self._state.save_snapshot_to_disk()

        # Clear scheduler
        self._scheduler.clear()

        # Shutdown bus
        await self._bus.shutdown()

        self._kernel_state = KernelState.STOPPED

        log.info(
            "kernel.shutdown_complete",
            reason=reason,
            events_processed=self._events_processed,
            uptime_seconds=round(self.uptime_seconds, 1),
        )

    # ── Metrics ───────────────────────────────────────────────────────

    @property
    def metrics(self) -> dict[str, Any]:
        """Return comprehensive kernel metrics."""
        return {
            "kernel_state": self._kernel_state,
            "uptime_seconds": round(self.uptime_seconds, 1),
            "events_processed": self._events_processed,
            "errors_count": self._errors_count,
            "modules": {
                name: {
                    "state": m.state.value,
                    "events_handled": m.events_handled,
                    "health": m.last_health_check.status.value,
                }
                for name, m in self._modules.items()
            },
            "scheduler": self._scheduler.metrics,
            "event_bus": self._bus.metrics,
            "state_manager": self._state.metrics,
        }
