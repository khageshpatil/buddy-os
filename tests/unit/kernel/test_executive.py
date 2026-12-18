"""Tests for buddy.kernel.executive — Executive Controller."""

from __future__ import annotations

from typing import Any

import pytest

from buddy.config import get_settings
from buddy.events import Event, EventType, InMemoryEventBus
from buddy.kernel.errors import KernelBootError
from buddy.kernel.executive import (
    CognitiveBudget,
    ExecutiveController,
    KernelState,
)
from buddy.kernel.module import (
    BaseModule,
    HealthCheck,
    ModuleInfo,
    ModuleResult,
    ModuleState,
)
from buddy.kernel.scheduler import Scheduler
from buddy.kernel.state import StateManager
from buddy.logging import configure_logging

# ── Fixtures ──────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _setup():
    get_settings.cache_clear()
    configure_logging()
    yield
    get_settings.cache_clear()


class EchoModule(BaseModule):
    """Test module that records received events."""

    def __init__(self, name: str = "echo", subscriptions: tuple[str, ...] = ("USER_INPUT.*",)):
        super().__init__(
            ModuleInfo(
                name=name,
                version="0.1.0",
                subscriptions=subscriptions,
            )
        )
        self.received: list[Event] = []

    async def handle(self, event: Event) -> ModuleResult:
        self.received.append(event)
        return ModuleResult(data=f"Echoed {event.type.value}")


class CrashingModule(BaseModule):
    """Module that crashes on the first N events."""

    def __init__(self, crash_count: int = 1):
        super().__init__(
            ModuleInfo(
                name="crasher",
                version="0.1.0",
                subscriptions=("TOOL.*",),
            )
        )
        self.call_count = 0
        self._crash_count = crash_count

    async def handle(self, event: Event) -> ModuleResult:
        self.call_count += 1
        if self.call_count <= self._crash_count:
            raise RuntimeError("Intentional crash")
        return ModuleResult()


class EmittingModule(BaseModule):
    """Module that emits follow-up events."""

    def __init__(self):
        super().__init__(
            ModuleInfo(
                name="emitter",
                version="0.1.0",
                subscriptions=("USER_INPUT.*",),
            )
        )

    async def handle(self, event: Event) -> ModuleResult:
        follow_up = Event.create(
            EventType.COGNITIVE_PLAN_CREATED,
            source="emitter",
            causation_id=event.id,
            trace_id=event.trace_id,
        )
        return ModuleResult(events=[follow_up])


class StatefulModule(BaseModule):
    """Module that produces state changes."""

    def __init__(self):
        super().__init__(
            ModuleInfo(
                name="stateful",
                version="0.1.0",
                subscriptions=("USER_INPUT.*",),
            )
        )

    async def handle(self, event: Event) -> ModuleResult:
        return ModuleResult(
            state_changes={"last_event_type": event.type.value},
        )


class DependentModule(BaseModule):
    """Module with dependencies for topological sort testing."""

    def __init__(self, name: str, deps: tuple[str, ...] = ()):
        super().__init__(
            ModuleInfo(
                name=name,
                version="0.1.0",
                dependencies=deps,
            )
        )


def make_controller(**kwargs: Any) -> ExecutiveController:
    return ExecutiveController(
        event_bus=InMemoryEventBus(),
        scheduler=Scheduler(),
        state_manager=StateManager(),
        **kwargs,
    )


# ── CognitiveBudget Tests ────────────────────────────────────────────────


class TestCognitiveBudget:
    def test_initial_state(self):
        b = CognitiveBudget()
        assert not b.is_exceeded

    def test_llm_budget_exceeded(self):
        b = CognitiveBudget(max_llm_calls=2)
        b.llm_calls = 2
        assert b.is_exceeded

    def test_tool_budget_exceeded(self):
        b = CognitiveBudget(max_tool_calls=5)
        b.tool_calls = 5
        assert b.is_exceeded

    def test_reset(self):
        b = CognitiveBudget()
        b.llm_calls = 100
        b.reset()
        assert b.llm_calls == 0
        assert not b.is_exceeded


# ── Boot Sequence ─────────────────────────────────────────────────────────


class TestBoot:
    async def test_boot_no_modules(self):
        """Kernel boots successfully with no modules."""
        ec = make_controller()
        await ec.boot()
        assert ec.kernel_state == KernelState.READY

    async def test_boot_with_module(self):
        """Kernel boots and starts a module."""
        ec = make_controller()
        echo = EchoModule()
        ec.register_module(echo)

        await ec.boot()
        assert ec.kernel_state == KernelState.READY
        managed = ec.get_module("echo")
        assert managed is not None
        assert managed.state == ModuleState.RUNNING

    async def test_boot_double_raises(self):
        """Cannot boot twice."""
        ec = make_controller()
        await ec.boot()
        with pytest.raises(KernelBootError):
            await ec.boot()

    async def test_boot_with_dependencies(self):
        """Modules start in dependency order."""
        ec = make_controller()
        mod_c = DependentModule("c", deps=("b",))
        mod_b = DependentModule("b", deps=("a",))
        mod_a = DependentModule("a")

        # Register in wrong order
        ec.register_module(mod_c)
        ec.register_module(mod_a)
        ec.register_module(mod_b)

        await ec.boot()
        assert ec.kernel_state == KernelState.READY

        # All should be running
        for name in ("a", "b", "c"):
            m = ec.get_module(name)
            assert m is not None
            assert m.state == ModuleState.RUNNING

    async def test_boot_circular_dependency_raises(self):
        """Circular dependencies are detected."""
        ec = make_controller()
        ec.register_module(DependentModule("a", deps=("b",)))
        ec.register_module(DependentModule("b", deps=("a",)))

        with pytest.raises(KernelBootError, match="Circular dependency"):
            await ec.boot()


# ── Module Registry ──────────────────────────────────────────────────────


class TestModuleRegistry:
    async def test_register_module(self):
        ec = make_controller()
        ec.register_module(EchoModule())
        assert "echo" in ec.module_names

    async def test_register_duplicate_ignored(self):
        ec = make_controller()
        ec.register_module(EchoModule())
        ec.register_module(EchoModule())  # Same name — ignored
        assert len(ec.module_names) == 1

    async def test_get_module_not_found(self):
        ec = make_controller()
        assert ec.get_module("nonexistent") is None


# ── Executive Loop ────────────────────────────────────────────────────────


class TestExecutiveLoop:
    async def test_event_dispatch_to_module(self):
        """Events published to the bus reach the subscribed module."""
        ec = make_controller()
        echo = EchoModule()
        ec.register_module(echo)
        await ec.boot()

        # Publish an event through the bus
        event = Event.create(EventType.USER_INPUT_TEXT_MESSAGE, source="test")
        await ec.event_bus.publish(event)

        assert len(echo.received) == 1
        assert echo.received[0].id == event.id

    async def test_run_with_idle_timeout(self):
        """Executive loop exits on idle timeout."""
        ec = make_controller()
        await ec.boot()

        # Run with short idle timeout — should exit quickly
        await ec.run(max_idle_seconds=0.1)
        assert not ec.is_running

    async def test_emitted_events_enqueued(self):
        """Events emitted by modules are enqueued in the scheduler."""
        ec = make_controller()
        emitter = EmittingModule()
        ec.register_module(emitter)
        await ec.boot()

        event = Event.create(EventType.USER_INPUT_TEXT_MESSAGE, source="test")
        await ec.event_bus.publish(event)

        # The emitted COGNITIVE_PLAN_CREATED event should be in the scheduler
        assert ec.scheduler.depth() >= 1

    async def test_state_changes_applied(self):
        """State changes from module results are applied to state manager."""
        ec = make_controller()
        stateful = StatefulModule()
        ec.register_module(stateful)
        await ec.boot()

        event = Event.create(EventType.USER_INPUT_TEXT_MESSAGE, source="test")
        await ec.event_bus.publish(event)

        assert ec.state_manager.get("stateful", "last_event_type") == "USER_INPUT.text_message"


# ── Module Crash and Recovery ────────────────────────────────────────────


class TestModuleCrash:
    async def test_crash_triggers_restart(self):
        """A crashing module is restarted by the supervisor."""
        ec = make_controller()
        crasher = CrashingModule(crash_count=1)
        ec.register_module(crasher)
        await ec.boot()

        event = Event.create(EventType.TOOL_CALL_REQUESTED, source="test")
        await ec.event_bus.publish(event)

        # After crash + restart, module should be running again
        managed = ec.get_module("crasher")
        assert managed is not None
        # Module was restarted
        assert managed.state in (ModuleState.RUNNING, ModuleState.STARTING)


# ── Health Checks ─────────────────────────────────────────────────────────


class TestHealthChecks:
    async def test_healthy_module(self):
        ec = make_controller()
        ec.register_module(EchoModule())
        await ec.boot()

        health = await ec.check_module_health("echo")
        assert health is not None
        assert health.status == HealthCheck.HEALTHY

    async def test_check_all_health(self):
        ec = make_controller()
        ec.register_module(EchoModule("a"))
        ec.register_module(EchoModule("b"))
        await ec.boot()

        results = await ec.check_all_health()
        assert len(results) == 2
        assert all(h.status == HealthCheck.HEALTHY for h in results.values())

    async def test_check_nonexistent_module(self):
        ec = make_controller()
        await ec.boot()
        assert await ec.check_module_health("nope") is None


# ── Shutdown ──────────────────────────────────────────────────────────────


class TestShutdown:
    async def test_graceful_shutdown(self):
        ec = make_controller()
        echo = EchoModule()
        ec.register_module(echo)
        await ec.boot()
        await ec.shutdown(reason="test")

        assert ec.kernel_state == KernelState.STOPPED
        managed = ec.get_module("echo")
        assert managed is not None
        assert managed.state == ModuleState.STOPPED

    async def test_shutdown_idempotent(self):
        ec = make_controller()
        await ec.boot()
        await ec.shutdown()
        await ec.shutdown()  # Should not raise

    async def test_shutdown_reverse_dependency_order(self):
        """Modules stop in reverse dependency order."""
        stop_order: list[str] = []

        class TrackingModule(BaseModule):
            async def stop(self) -> None:
                stop_order.append(self.info.name)

        ec = make_controller()
        ec.register_module(TrackingModule(ModuleInfo(name="a", version="0.1.0")))
        ec.register_module(
            TrackingModule(
                ModuleInfo(
                    name="b",
                    version="0.1.0",
                    dependencies=("a",),
                )
            )
        )
        ec.register_module(
            TrackingModule(
                ModuleInfo(
                    name="c",
                    version="0.1.0",
                    dependencies=("b",),
                )
            )
        )

        await ec.boot()
        await ec.shutdown()

        assert stop_order == ["c", "b", "a"]


# ── Metrics ───────────────────────────────────────────────────────────────


class TestMetrics:
    async def test_kernel_metrics(self):
        ec = make_controller()
        ec.register_module(EchoModule())
        await ec.boot()

        m = ec.metrics
        assert m["kernel_state"] == KernelState.READY
        assert "modules" in m
        assert "scheduler" in m
        assert "event_bus" in m
        assert "state_manager" in m
        assert m["modules"]["echo"]["state"] == "running"
