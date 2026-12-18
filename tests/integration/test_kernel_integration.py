"""
Integration tests for the Buddy OS Kernel.

These tests exercise the full kernel stack end-to-end:
Event Bus → Scheduler → Executive Controller → Module dispatch → State

This validates that all Sprint 1.1-1.3 components work together
as a cohesive runtime.
"""

from __future__ import annotations

import pytest

from buddy.config import get_settings
from buddy.events.bus import InMemoryEventBus
from buddy.events.types import Event, EventType
from buddy.kernel.executive import ExecutiveController, KernelState
from buddy.kernel.module import (
    BaseModule,
    HealthCheck,
    HealthStatus,
    ModuleInfo,
    ModuleResult,
    ModuleState,
)
from buddy.kernel.scheduler import Scheduler
from buddy.kernel.state import StateManager
from buddy.logging import configure_logging


@pytest.fixture(autouse=True)
def _setup():
    get_settings.cache_clear()
    configure_logging()
    yield
    get_settings.cache_clear()


# ── Test Modules ──────────────────────────────────────────────────────────


class CognitiveRouter(BaseModule):
    """Simplified cognitive router: receives user input, emits plan events."""

    def __init__(self):
        super().__init__(
            ModuleInfo(
                name="cognitive_router",
                version="0.1.0",
                subscriptions=("USER_INPUT.*",),
            )
        )
        self.routed_count = 0

    async def handle(self, event: Event) -> ModuleResult:
        self.routed_count += 1
        plan_event = Event.create(
            EventType.COGNITIVE_PLAN_CREATED,
            source="cognitive_router",
            causation_id=event.id,
            trace_id=event.trace_id,
            payload={"original_message": event.payload.get("message", "")},
        )
        return ModuleResult(
            events=[plan_event],
            state_changes={"last_routed": event.type.value},
        )


class Planner(BaseModule):
    """Simplified planner: receives plan events, emits response events."""

    def __init__(self):
        super().__init__(
            ModuleInfo(
                name="planner",
                version="0.1.0",
                dependencies=("cognitive_router",),
                subscriptions=("COGNITIVE.plan_created", "COGNITIVE.plan_step_completed"),
            )
        )
        self.plans_created = 0

    async def handle(self, event: Event) -> ModuleResult:
        self.plans_created += 1
        response = Event.create(
            EventType.COGNITIVE_RESPONSE_GENERATED,
            source="planner",
            causation_id=event.id,
            trace_id=event.trace_id,
            payload={"response": "Plan executed successfully"},
        )
        return ModuleResult(
            events=[response],
            state_changes={"plans_total": self.plans_created},
        )


class MemoryWriter(BaseModule):
    """Simplified memory: records responses to state."""

    def __init__(self):
        super().__init__(
            ModuleInfo(
                name="memory_writer",
                version="0.1.0",
                subscriptions=("COGNITIVE.response_generated",),
            )
        )
        self.writes = 0

    async def handle(self, event: Event) -> ModuleResult:
        self.writes += 1
        return ModuleResult(
            state_changes={
                "last_response": event.payload.get("response", ""),
                "total_writes": self.writes,
            },
        )


class HealthyModule(BaseModule):
    """Always healthy."""

    def __init__(self, name: str):
        super().__init__(ModuleInfo(name=name, version="0.1.0"))


class DegradedModule(BaseModule):
    """Reports degraded health after N checks."""

    def __init__(self, degrade_after: int = 2):
        super().__init__(ModuleInfo(name="degraded_mod", version="0.1.0"))
        self._check_count = 0
        self._degrade_after = degrade_after

    async def health(self) -> HealthStatus:
        self._check_count += 1
        if self._check_count >= self._degrade_after:
            return HealthStatus.degraded("High memory usage", memory_pct=92)
        return HealthStatus.healthy()


def make_kernel() -> ExecutiveController:
    return ExecutiveController(
        event_bus=InMemoryEventBus(),
        scheduler=Scheduler(),
        state_manager=StateManager(),
    )


# ── End-to-End Pipeline ──────────────────────────────────────────────────


class TestEndToEndPipeline:
    """Full event pipeline: user input → routing → planning → memory."""

    async def test_full_event_chain(self):
        """
        Simulate a user message flowing through the entire pipeline.

        USER_INPUT.text_message
            → CognitiveRouter → COGNITIVE.plan_created
            → Planner → COGNITIVE.response_generated
            → MemoryWriter → state written

        This exercises: Event Bus, Scheduler, Module dispatch,
        event emission, state propagation, and multi-module coordination.
        """
        kernel = make_kernel()
        router = CognitiveRouter()
        planner = Planner()
        memory = MemoryWriter()

        kernel.register_module(router)
        kernel.register_module(planner)
        kernel.register_module(memory)

        await kernel.boot()
        assert kernel.kernel_state == KernelState.READY

        # Simulate user input
        user_event = Event.create(
            EventType.USER_INPUT_TEXT_MESSAGE,
            source="surface.desktop",
            payload={"message": "What's the weather like?"},
        )
        await kernel.event_bus.publish(user_event)

        # The router should have handled the user event
        assert router.routed_count == 1

        # The router emitted a plan_created event → scheduler
        assert kernel.scheduler.depth() >= 1

        # Process the scheduler queue to dispatch remaining events
        # (plan_created → planner, response_generated → memory)
        for _ in range(10):
            work = kernel.scheduler.next()
            if work is None:
                break
            await kernel.event_bus.publish(work.event)

        # Planner should have handled the plan event
        assert planner.plans_created >= 1

        # Memory should have recorded the response
        assert memory.writes >= 1

        # State should reflect the chain
        assert (
            kernel.state_manager.get("cognitive_router", "last_routed") == "USER_INPUT.text_message"
        )
        assert kernel.state_manager.get("planner", "plans_total") is not None
        assert (
            kernel.state_manager.get("memory_writer", "last_response")
            == "Plan executed successfully"
        )

        await kernel.shutdown()
        assert kernel.kernel_state == KernelState.STOPPED


# ── Boot + Shutdown Lifecycle ────────────────────────────────────────────


class TestLifecycle:
    async def test_boot_start_run_stop(self):
        """Complete lifecycle: boot → run (with idle timeout) → shutdown."""
        kernel = make_kernel()
        kernel.register_module(HealthyModule("mod_a"))
        kernel.register_module(HealthyModule("mod_b"))

        await kernel.boot()
        assert kernel.kernel_state in (KernelState.READY, KernelState.DEGRADED)

        # Run with short timeout
        await kernel.run(max_idle_seconds=0.05)
        assert not kernel.is_running

        await kernel.shutdown()
        assert kernel.kernel_state == KernelState.STOPPED
        assert kernel.uptime_seconds > 0

    async def test_dependency_ordered_startup(self):
        """Modules start in correct dependency order."""
        kernel = make_kernel()

        # Register in reverse order
        kernel.register_module(Planner())  # depends on cognitive_router
        kernel.register_module(CognitiveRouter())

        await kernel.boot()

        # Both should be running (planner waited for router)
        assert kernel.get_module("cognitive_router") is not None
        assert kernel.get_module("cognitive_router").state == ModuleState.RUNNING
        assert kernel.get_module("planner") is not None
        assert kernel.get_module("planner").state == ModuleState.RUNNING

        await kernel.shutdown()


# ── State Persistence ────────────────────────────────────────────────────


class TestStatePersistence:
    async def test_state_survives_snapshot(self, tmp_path):
        """State written by modules persists across kernel restarts."""
        # Kernel 1: boot, process event, shutdown (saves snapshot)
        kernel1 = make_kernel()
        kernel1._state = StateManager(data_dir=tmp_path)
        router = CognitiveRouter()
        kernel1.register_module(router)
        await kernel1.boot()

        event = Event.create(
            EventType.USER_INPUT_TEXT_MESSAGE,
            source="test",
            payload={"message": "hello"},
        )
        await kernel1.event_bus.publish(event)
        await kernel1.shutdown()

        # Kernel 2: boot from snapshot
        kernel2 = make_kernel()
        kernel2._state = StateManager(data_dir=tmp_path)
        await kernel2.boot()

        # State should be restored
        assert (
            kernel2.state_manager.get("cognitive_router", "last_routed")
            == "USER_INPUT.text_message"
        )

        await kernel2.shutdown()


# ── Health Check Integration ─────────────────────────────────────────────


class TestHealthIntegration:
    async def test_health_check_all_modules(self):
        kernel = make_kernel()
        kernel.register_module(HealthyModule("a"))
        kernel.register_module(HealthyModule("b"))
        await kernel.boot()

        results = await kernel.check_all_health()
        assert len(results) == 2
        assert all(h.status == HealthCheck.HEALTHY for h in results.values())

        await kernel.shutdown()

    async def test_degraded_module_detected(self):
        kernel = make_kernel()
        degraded = DegradedModule(degrade_after=2)  # Healthy on boot, degrades on 2nd check
        kernel.register_module(degraded)
        await kernel.boot()

        # Module should be running after boot (1st health check was healthy)
        managed = kernel.get_module("degraded_mod")
        assert managed is not None
        assert managed.state == ModuleState.RUNNING

        # 2nd health check → degraded
        health = await kernel.check_module_health("degraded_mod")
        assert health is not None
        assert health.status == HealthCheck.DEGRADED

        # Module should transition to DEGRADED state
        managed = kernel.get_module("degraded_mod")
        assert managed is not None
        assert managed.state == ModuleState.DEGRADED

        await kernel.shutdown()


# ── Metrics Integration ──────────────────────────────────────────────────


class TestMetricsIntegration:
    async def test_comprehensive_metrics(self):
        kernel = make_kernel()
        kernel.register_module(CognitiveRouter())
        await kernel.boot()

        event = Event.create(EventType.USER_INPUT_TEXT_MESSAGE, source="test")
        await kernel.event_bus.publish(event)

        m = kernel.metrics
        assert m["kernel_state"] == KernelState.READY
        assert "cognitive_router" in m["modules"]
        assert m["modules"]["cognitive_router"]["state"] == "running"
        assert m["modules"]["cognitive_router"]["events_handled"] >= 1
        assert m["event_bus"]["total_published"] > 0
        assert m["state_manager"]["module_count"] >= 1

        await kernel.shutdown()


# ── Event Tracing ─────────────────────────────────────────────────────────


class TestEventTracing:
    async def test_trace_propagation(self):
        """trace_id and causation_id chain through the pipeline."""
        kernel = make_kernel()
        router = CognitiveRouter()
        kernel.register_module(router)
        await kernel.boot()

        user_event = Event.create(
            EventType.USER_INPUT_TEXT_MESSAGE,
            source="test",
            trace_id="trace_test_123",
        )
        await kernel.event_bus.publish(user_event)

        # The emitted plan event should have the same trace_id
        work = kernel.scheduler.next()
        assert work is not None
        assert work.event.trace_id == "trace_test_123"
        assert work.event.causation_id == user_event.id

        await kernel.shutdown()
