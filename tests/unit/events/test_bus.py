"""Tests for buddy.events.bus — InMemoryEventBus."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from buddy.config import get_settings
from buddy.events.bus import _QUEUE_MAX, InMemoryEventBus
from buddy.events.types import Event, EventType
from buddy.logging import configure_logging

# ── Fixtures ──────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _setup_logging():
    """Ensure logging is configured for tests."""
    get_settings.cache_clear()
    configure_logging()
    yield
    get_settings.cache_clear()


@pytest.fixture
def bus() -> InMemoryEventBus:
    """Fresh event bus for each test."""
    return InMemoryEventBus(history_limit=100)


def make_event(
    event_type: EventType = EventType.USER_INPUT_TEXT_MESSAGE,
    source: str = "test",
    **kwargs,
) -> Event:
    """Helper to create test events."""
    return Event.create(event_type, source=source, **kwargs)


# ── Publish / Subscribe ──────────────────────────────────────────────────


class TestPubSub:
    """Core publish/subscribe functionality."""

    async def test_exact_match_delivery(self, bus: InMemoryEventBus):
        """Events are delivered to exact-match subscribers."""
        handler = AsyncMock()
        bus.subscribe(
            "USER_INPUT.text_message",
            handler,
            subscriber_id="router",
        )

        event = make_event()
        await bus.publish(event)

        handler.assert_called_once_with(event)

    async def test_wildcard_delivery(self, bus: InMemoryEventBus):
        """Wildcard subscribers receive all events in a category."""
        handler = AsyncMock()
        bus.subscribe("USER_INPUT.*", handler, subscriber_id="router")

        # Should match
        text_event = make_event(EventType.USER_INPUT_TEXT_MESSAGE)
        await bus.publish(text_event)

        voice_event = make_event(EventType.USER_INPUT_VOICE_UTTERANCE)
        await bus.publish(voice_event)

        # Should NOT match
        tool_event = make_event(EventType.TOOL_CALL_REQUESTED)
        await bus.publish(tool_event)

        assert handler.call_count == 2
        handler.assert_any_call(text_event)
        handler.assert_any_call(voice_event)

    async def test_multiple_subscribers(self, bus: InMemoryEventBus):
        """Multiple subscribers for the same pattern all receive the event."""
        h1 = AsyncMock()
        h2 = AsyncMock()
        bus.subscribe("SYSTEM.*", h1, subscriber_id="module_a")
        bus.subscribe("SYSTEM.*", h2, subscriber_id="module_b")

        event = make_event(EventType.SYSTEM_HEARTBEAT)
        await bus.publish(event)

        h1.assert_called_once_with(event)
        h2.assert_called_once_with(event)

    async def test_no_subscribers_does_not_crash(self, bus: InMemoryEventBus):
        """Publishing with no subscribers should log a warning but not crash."""
        event = make_event(EventType.TIMER_PERIODIC_TICK)
        await bus.publish(event)  # No error

    async def test_unsubscribe(self, bus: InMemoryEventBus):
        """After unsubscribe, handler should not receive events."""
        handler = AsyncMock()
        bus.subscribe("SYSTEM.*", handler, subscriber_id="module_a")
        bus.unsubscribe("SYSTEM.*", "module_a")

        await bus.publish(make_event(EventType.SYSTEM_HEARTBEAT))
        handler.assert_not_called()

    async def test_unsubscribe_all(self, bus: InMemoryEventBus):
        """unsubscribe_all removes all subscriptions for a subscriber."""
        handler = AsyncMock()
        bus.subscribe("SYSTEM.*", handler, subscriber_id="module_a")
        bus.subscribe("USER_INPUT.*", handler, subscriber_id="module_a")
        bus.unsubscribe_all("module_a")

        await bus.publish(make_event(EventType.SYSTEM_HEARTBEAT))
        await bus.publish(make_event(EventType.USER_INPUT_TEXT_MESSAGE))
        handler.assert_not_called()


# ── Targeted Delivery ────────────────────────────────────────────────────


class TestTargetedDelivery:
    """Events with a target are delivered only to the matching subscriber."""

    async def test_targeted_event(self, bus: InMemoryEventBus):
        """Only the targeted subscriber receives the event."""
        h_target = AsyncMock()
        h_other = AsyncMock()
        bus.subscribe("TOOL.*", h_target, subscriber_id="mcp_host")
        bus.subscribe("TOOL.*", h_other, subscriber_id="logger")

        event = make_event(EventType.TOOL_CALL_REQUESTED, target="mcp_host")
        await bus.publish(event)

        h_target.assert_called_once_with(event)
        h_other.assert_not_called()

    async def test_targeted_event_no_match(self, bus: InMemoryEventBus):
        """A targeted event with no matching subscriber goes to DLQ."""
        handler = AsyncMock()
        bus.subscribe("TOOL.*", handler, subscriber_id="wrong_id")

        event = make_event(EventType.TOOL_CALL_REQUESTED, target="nonexistent")
        await bus.publish(event)

        handler.assert_not_called()
        assert len(bus.dead_letter_queue) == 1
        assert bus.dead_letter_queue[0].failure_reason == "no_subscriber"


# ── Error Handling and Retries ────────────────────────────────────────────


class TestRetries:
    """Retry and dead-letter behavior."""

    async def test_handler_error_triggers_retry(self, bus: InMemoryEventBus):
        """A failing handler triggers retries up to max_retries."""
        call_count = 0

        async def flaky_handler(event: Event):
            nonlocal call_count
            call_count += 1
            if call_count < 4:  # Fail first 3 times
                raise RuntimeError("Transient failure")

        bus.subscribe("TOOL.*", flaky_handler, subscriber_id="flaky")

        event = make_event(EventType.TOOL_CALL_REQUESTED)
        await bus.publish(event)

        # 1 original + 3 retries = 4 calls total
        assert call_count == 4

    async def test_exhausted_retries_go_to_dlq(self, bus: InMemoryEventBus):
        """Events that exhaust retries are dead-lettered."""

        async def always_fail(event: Event):
            raise RuntimeError("Permanent failure")

        bus.subscribe("TOOL.*", always_fail, subscriber_id="broken")

        event = make_event(EventType.TOOL_CALL_REQUESTED)
        await bus.publish(event)

        # 1 original + 3 retries → dead letter
        dlq = bus.dead_letter_queue
        assert len(dlq) == 1
        assert dlq[0].failure_reason == "handler_error"
        assert dlq[0].subscriber_id == "broken"


# ── Dead Letter Queue ────────────────────────────────────────────────────


class TestDeadLetterQueue:
    """DLQ management."""

    async def test_drain_dead_letters(self, bus: InMemoryEventBus):
        """drain_dead_letters returns and clears the DLQ."""

        async def fail(event: Event):
            raise RuntimeError("fail")

        bus.subscribe("TOOL.*", fail, subscriber_id="broken")
        await bus.publish(make_event(EventType.TOOL_CALL_REQUESTED))

        entries = bus.drain_dead_letters()
        assert len(entries) >= 1
        assert len(bus.dead_letter_queue) == 0


# ── Backpressure ──────────────────────────────────────────────────────────


class TestBackpressure:
    """Backpressure enforcement."""

    async def test_queue_full_dead_letters(self, bus: InMemoryEventBus):
        """When a subscriber's pending count reaches max, events are dead-lettered."""
        # Simulate a slow handler that blocks
        slow_event = asyncio.Event()

        async def slow_handler(event: Event):
            await slow_event.wait()

        bus.subscribe("SYSTEM.*", slow_handler, subscriber_id="slow")

        # Artificially set pending count to max
        bus._pending_counts["slow"] = _QUEUE_MAX

        event = make_event(EventType.SYSTEM_HEARTBEAT)
        await bus.publish(event)

        dlq = bus.dead_letter_queue
        assert len(dlq) == 1
        assert dlq[0].failure_reason == "queue_full"


# ── History ───────────────────────────────────────────────────────────────


class TestHistory:
    """Event history for replay/debugging."""

    async def test_history_records_events(self, bus: InMemoryEventBus):
        """Published events are recorded in history."""
        event = make_event()
        await bus.publish(event)

        assert len(bus.history) == 1
        assert bus.history[0].id == event.id

    async def test_history_bounded(self):
        """History is bounded to the configured limit."""
        bus = InMemoryEventBus(history_limit=5)
        for _ in range(10):
            await bus.publish(make_event())

        assert len(bus.history) == 5


# ── Metrics ───────────────────────────────────────────────────────────────


class TestMetrics:
    """Observability metrics."""

    async def test_metrics_tracking(self, bus: InMemoryEventBus):
        """Metrics are updated on publish/deliver."""
        handler = AsyncMock()
        bus.subscribe("USER_INPUT.*", handler, subscriber_id="router")

        await bus.publish(make_event())
        await bus.publish(make_event())

        m = bus.metrics
        assert m["total_published"] == 2
        assert m["total_delivered"] == 2
        assert m["subscriber_count"] == 1


# ── Shutdown ──────────────────────────────────────────────────────────────


class TestShutdown:
    """Bus lifecycle."""

    async def test_shutdown_clears_subscriptions(self, bus: InMemoryEventBus):
        """After shutdown, no subscriptions remain."""
        handler = AsyncMock()
        bus.subscribe("USER_INPUT.*", handler, subscriber_id="router")

        await bus.shutdown()

        # Verify subscriptions are cleared
        assert bus.metrics["subscriber_count"] == 0
