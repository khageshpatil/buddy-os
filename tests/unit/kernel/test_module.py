"""Tests for buddy.kernel.module — KernelModule protocol and lifecycle."""

from __future__ import annotations

import pytest

from buddy.events.types import Event, EventType
from buddy.kernel.module import (
    VALID_TRANSITIONS,
    BaseModule,
    HealthCheck,
    HealthStatus,
    ModuleInfo,
    ModuleResult,
    ModuleState,
    SupervisorConfig,
    SupervisorState,
    is_valid_transition,
)

# ── ModuleState Tests ─────────────────────────────────────────────────────


class TestModuleState:
    """Tests for the lifecycle state machine."""

    def test_all_states_present(self):
        expected = {
            "registered",
            "starting",
            "running",
            "degraded",
            "stopping",
            "stopped",
            "crashed",
            "failed",
            "restarting",
        }
        actual = {s.value for s in ModuleState}
        assert actual == expected

    def test_valid_transitions_from_registered(self):
        assert is_valid_transition(ModuleState.REGISTERED, ModuleState.STARTING)
        assert not is_valid_transition(ModuleState.REGISTERED, ModuleState.RUNNING)

    def test_valid_transitions_from_starting(self):
        assert is_valid_transition(ModuleState.STARTING, ModuleState.RUNNING)
        assert is_valid_transition(ModuleState.STARTING, ModuleState.FAILED)
        assert not is_valid_transition(ModuleState.STARTING, ModuleState.STOPPED)

    def test_valid_transitions_from_running(self):
        assert is_valid_transition(ModuleState.RUNNING, ModuleState.DEGRADED)
        assert is_valid_transition(ModuleState.RUNNING, ModuleState.STOPPING)
        assert is_valid_transition(ModuleState.RUNNING, ModuleState.CRASHED)
        assert not is_valid_transition(ModuleState.RUNNING, ModuleState.REGISTERED)

    def test_valid_transitions_from_crashed(self):
        assert is_valid_transition(ModuleState.CRASHED, ModuleState.RESTARTING)
        assert not is_valid_transition(ModuleState.CRASHED, ModuleState.RUNNING)

    def test_stopped_is_terminal(self):
        """STOPPED has no valid outgoing transitions."""
        for state in ModuleState:
            assert not is_valid_transition(ModuleState.STOPPED, state)

    def test_all_states_have_transition_entry(self):
        """Every state must appear in VALID_TRANSITIONS."""
        for state in ModuleState:
            assert state in VALID_TRANSITIONS


# ── HealthStatus Tests ────────────────────────────────────────────────────


class TestHealthStatus:
    def test_healthy(self):
        h = HealthStatus.healthy()
        assert h.status == HealthCheck.HEALTHY
        assert h.message == "OK"

    def test_degraded(self):
        h = HealthStatus.degraded("High latency", p99_ms=250)
        assert h.status == HealthCheck.DEGRADED
        assert h.details == {"p99_ms": 250}

    def test_unhealthy(self):
        h = HealthStatus.unhealthy("DB connection lost")
        assert h.status == HealthCheck.UNHEALTHY

    def test_immutable(self):
        h = HealthStatus.healthy()
        with pytest.raises(AttributeError):
            h.status = HealthCheck.UNHEALTHY  # type: ignore[misc]


# ── ModuleResult Tests ────────────────────────────────────────────────────


class TestModuleResult:
    def test_default_values(self):
        r = ModuleResult()
        assert r.events == []
        assert r.state_changes == {}
        assert r.data is None
        assert r.success is True
        assert r.error is None

    def test_with_events(self):
        event = Event.create(EventType.SYSTEM_HEARTBEAT, source="test")
        r = ModuleResult(events=[event])
        assert len(r.events) == 1

    def test_with_error(self):
        r = ModuleResult(success=False, error="something broke")
        assert not r.success
        assert r.error == "something broke"


# ── ModuleInfo Tests ──────────────────────────────────────────────────────


class TestModuleInfo:
    def test_creation(self):
        info = ModuleInfo(
            name="test_module",
            version="1.0.0",
            description="A test module",
            dependencies=("memory_service",),
            subscriptions=("USER_INPUT.*",),
        )
        assert info.name == "test_module"
        assert info.version == "1.0.0"
        assert info.dependencies == ("memory_service",)

    def test_immutable(self):
        info = ModuleInfo(name="test", version="1.0.0")
        with pytest.raises(AttributeError):
            info.name = "hacked"  # type: ignore[misc]


# ── SupervisorState Tests ─────────────────────────────────────────────────


class TestSupervisorState:
    def test_initial_state(self):
        s = SupervisorState()
        assert s.restart_count == 0
        assert s.should_restart is True

    def test_record_restart(self):
        s = SupervisorState()
        s.record_restart()
        assert s.restart_count == 1

    def test_max_restarts_exceeded(self):
        config = SupervisorConfig(max_restarts=3, restart_window_seconds=60.0)
        s = SupervisorState(config)
        for _ in range(3):
            s.record_restart()
        assert not s.should_restart

    def test_backoff_exponential(self):
        s = SupervisorState(SupervisorConfig(backoff_base_seconds=1.0))
        s.record_restart()  # consecutive_failures = 1
        assert s.backoff_seconds == 1.0
        s.record_restart()  # consecutive_failures = 2
        assert s.backoff_seconds == 2.0
        s.record_restart()  # consecutive_failures = 3
        assert s.backoff_seconds == 4.0

    def test_backoff_max_cap(self):
        config = SupervisorConfig(backoff_base_seconds=1.0, backoff_max_seconds=8.0)
        s = SupervisorState(config)
        for _ in range(10):
            s.record_restart()
        assert s.backoff_seconds <= 8.0

    def test_record_success_resets_consecutive(self):
        s = SupervisorState()
        s.record_restart()
        s.record_restart()
        s.record_success()
        s.record_restart()
        assert s.backoff_seconds == 1.0  # Reset to base


# ── BaseModule Tests ──────────────────────────────────────────────────────


class TestBaseModule:
    def _make_module(self) -> BaseModule:
        return BaseModule(ModuleInfo(name="test", version="0.1.0"))

    def test_info(self):
        m = self._make_module()
        assert m.info.name == "test"

    async def test_lifecycle(self):
        m = self._make_module()
        await m.init({})
        await m.start()
        h = await m.health()
        assert h.status == HealthCheck.HEALTHY
        await m.stop()

    async def test_handle_default(self):
        m = self._make_module()
        event = Event.create(EventType.SYSTEM_HEARTBEAT, source="test")
        result = await m.handle(event)
        assert isinstance(result, ModuleResult)

    def test_checkpoint_restore(self):
        m = self._make_module()
        m._state = {"key": "value"}
        snap = m.checkpoint()
        assert snap == {"key": "value"}

        m2 = self._make_module()
        m2.restore(snap)
        assert m2._state == {"key": "value"}

    def test_checkpoint_returns_copy(self):
        """Checkpoint should return a copy, not a reference."""
        m = self._make_module()
        m._state = {"key": "value"}
        snap = m.checkpoint()
        snap["key"] = "modified"
        assert m._state["key"] == "value"


# ── Protocol Compliance ──────────────────────────────────────────────────


class TestProtocolCompliance:
    def test_base_module_implements_protocol(self):
        """BaseModule should satisfy the KernelModule protocol."""
        from buddy.kernel.module import KernelModule

        m = BaseModule(ModuleInfo(name="test", version="0.1.0"))
        assert isinstance(m, KernelModule)
