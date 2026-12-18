"""Tests for buddy.kernel.scheduler — Multi-level priority queue."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import pytest

from buddy.config import get_settings
from buddy.events.types import Event, EventType, Priority
from buddy.kernel.errors import QueueFullError
from buddy.kernel.scheduler import (
    MAX_STARVATION_SECONDS,
    Scheduler,
    WorkItem,
)
from buddy.logging import configure_logging


@pytest.fixture(autouse=True)
def _setup():
    get_settings.cache_clear()
    configure_logging()
    yield
    get_settings.cache_clear()


def make_event(
    event_type: EventType = EventType.USER_INPUT_TEXT_MESSAGE,
    priority: Priority | None = None,
    deadline: datetime | None = None,
    source: str = "test",
) -> Event:
    return Event.create(event_type, source=source, priority=priority, deadline=deadline)


# ── WorkItem Tests ────────────────────────────────────────────────────────


class TestWorkItem:
    def test_age(self):
        item = WorkItem(
            event=make_event(),
            priority=Priority.CRITICAL,
            target_module=None,
        )
        time.sleep(0.01)
        assert item.age_seconds >= 0

    def test_no_deadline(self):
        item = WorkItem(
            event=make_event(),
            priority=Priority.CRITICAL,
            target_module=None,
        )
        assert item.deadline_seconds_remaining is None
        assert item.is_expired is False

    def test_future_deadline(self):
        deadline = datetime.now(tz=timezone.utc) + timedelta(hours=1)
        item = WorkItem(
            event=make_event(deadline=deadline),
            priority=Priority.INTERACTIVE,
            target_module=None,
        )
        remaining = item.deadline_seconds_remaining
        assert remaining is not None
        assert remaining > 3500  # ~1 hour

    def test_past_deadline_is_expired(self):
        deadline = datetime.now(tz=timezone.utc) - timedelta(seconds=10)
        item = WorkItem(
            event=make_event(deadline=deadline),
            priority=Priority.BACKGROUND,
            target_module=None,
        )
        assert item.is_expired is True


# ── Enqueue Tests ─────────────────────────────────────────────────────────


class TestEnqueue:
    def test_enqueue_basic(self):
        s = Scheduler()
        event = make_event()
        item = s.enqueue(event)
        assert item.event == event
        assert s.depth() == 1

    def test_enqueue_respects_priority(self):
        s = Scheduler()
        s.enqueue(make_event(EventType.USER_INPUT_TEXT_MESSAGE))  # CRITICAL
        s.enqueue(make_event(EventType.SYSTEM_HEARTBEAT))  # IDLE

        assert s.depth(Priority.CRITICAL) == 1
        assert s.depth(Priority.IDLE) == 1

    def test_enqueue_with_target_module(self):
        s = Scheduler()
        item = s.enqueue(make_event(), target_module="planner")
        assert item.target_module == "planner"

    def test_queue_full_raises(self):
        s = Scheduler(max_queue_depth=2)
        s.enqueue(make_event())
        s.enqueue(make_event())
        with pytest.raises(QueueFullError):
            s.enqueue(make_event())


# ── Dequeue Priority Order ───────────────────────────────────────────────


class TestDequeueOrder:
    def test_critical_first(self):
        """CRITICAL always dequeued before anything else."""
        s = Scheduler()
        s.enqueue(make_event(EventType.SYSTEM_HEARTBEAT))  # IDLE
        s.enqueue(make_event(EventType.MEMORY_WRITTEN))  # BACKGROUND
        s.enqueue(make_event(EventType.TOOL_CALL_REQUESTED))  # INTERACTIVE
        s.enqueue(make_event(EventType.USER_INPUT_TEXT_MESSAGE))  # CRITICAL

        item = s.next()
        assert item is not None
        assert item.priority == Priority.CRITICAL

    def test_interactive_before_background(self):
        s = Scheduler()
        s.enqueue(make_event(EventType.MEMORY_WRITTEN))  # BACKGROUND
        s.enqueue(make_event(EventType.TOOL_CALL_REQUESTED))  # INTERACTIVE

        item = s.next()
        assert item is not None
        assert item.priority == Priority.INTERACTIVE

    def test_background_before_idle(self):
        s = Scheduler()
        s.enqueue(make_event(EventType.SYSTEM_HEARTBEAT))  # IDLE
        s.enqueue(make_event(EventType.MEMORY_WRITTEN))  # BACKGROUND

        item = s.next()
        assert item is not None
        assert item.priority == Priority.BACKGROUND

    def test_fifo_within_level(self):
        """Items at the same priority are served FIFO."""
        s = Scheduler()
        e1 = make_event(EventType.TOOL_CALL_REQUESTED)
        e2 = make_event(EventType.TOOL_CALL_COMPLETED)
        s.enqueue(e1)
        s.enqueue(e2)

        item1 = s.next()
        item2 = s.next()
        assert item1 is not None and item2 is not None
        assert item1.event.id == e1.id
        assert item2.event.id == e2.id

    def test_empty_returns_none(self):
        s = Scheduler()
        assert s.next() is None

    def test_is_empty(self):
        s = Scheduler()
        assert s.is_empty
        s.enqueue(make_event())
        assert not s.is_empty
        s.next()
        assert s.is_empty


# ── Starvation Prevention ────────────────────────────────────────────────


class TestStarvation:
    def test_background_served_when_starved(self):
        """
        If BACKGROUND has been waiting > MAX_STARVATION_SECONDS while
        INTERACTIVE items keep arriving, BACKGROUND gets served once.
        """
        s = Scheduler()

        # Enqueue a BACKGROUND item
        bg_event = make_event(EventType.MEMORY_WRITTEN)
        s.enqueue(bg_event)

        # Enqueue an INTERACTIVE item
        int_event = make_event(EventType.TOOL_CALL_REQUESTED)
        s.enqueue(int_event)

        # Artificially age the BACKGROUND last-served time
        s._last_served[Priority.BACKGROUND] = time.monotonic() - MAX_STARVATION_SECONDS - 1

        # Next should serve BACKGROUND (starvation prevention)
        item = s.next()
        assert item is not None
        assert item.event.id == bg_event.id
        assert item.priority == Priority.BACKGROUND


# ── Deadline Promotion ───────────────────────────────────────────────────


class TestDeadlinePromotion:
    def test_approaching_deadline_promoted(self):
        """Items with approaching deadlines are promoted to INTERACTIVE."""
        s = Scheduler()

        # Enqueue a BACKGROUND item with a deadline 1 second from now
        deadline = datetime.now(tz=timezone.utc) + timedelta(seconds=1)
        event = make_event(
            EventType.MEMORY_WRITTEN,
            deadline=deadline,
        )
        s.enqueue(event)

        assert s.depth(Priority.BACKGROUND) == 1
        assert s.depth(Priority.INTERACTIVE) == 0

        # Call next() which triggers promotion
        item = s.next()
        assert item is not None
        assert item.priority == Priority.INTERACTIVE

    def test_distant_deadline_not_promoted(self):
        """Items with distant deadlines stay at their original level."""
        s = Scheduler()

        deadline = datetime.now(tz=timezone.utc) + timedelta(hours=1)
        event = make_event(EventType.MEMORY_WRITTEN, deadline=deadline)
        s.enqueue(event)

        item = s.next()
        assert item is not None
        assert item.priority == Priority.BACKGROUND


# ── Expired Item Cleanup ─────────────────────────────────────────────────


class TestExpiredCleanup:
    def test_expired_items_dropped(self):
        """Items past their deadline are dropped during scheduling."""
        s = Scheduler()

        deadline = datetime.now(tz=timezone.utc) - timedelta(seconds=10)
        event = make_event(EventType.MEMORY_WRITTEN, deadline=deadline)
        s.enqueue(event)

        # next() should return None because the expired item is dropped
        item = s.next()
        assert item is None
        assert s.depth() == 0


# ── Peek ──────────────────────────────────────────────────────────────────


class TestPeek:
    def test_peek_without_dequeue(self):
        s = Scheduler()
        event = make_event()
        s.enqueue(event)

        peeked = s.peek(Priority.CRITICAL)
        assert peeked is not None
        assert peeked.event.id == event.id
        assert s.depth() == 1  # Still in queue

    def test_peek_empty(self):
        s = Scheduler()
        assert s.peek(Priority.CRITICAL) is None


# ── Metrics ───────────────────────────────────────────────────────────────


class TestMetrics:
    def test_metrics_tracking(self):
        s = Scheduler()
        s.enqueue(make_event())
        s.enqueue(make_event(EventType.SYSTEM_HEARTBEAT))
        s.next()

        m = s.metrics
        assert m["total_enqueued"] == 2
        assert m["total_dequeued"] == 1
        assert m["queue_depths"]["CRITICAL"] == 0
        assert m["queue_depths"]["IDLE"] == 1


# ── Clear ─────────────────────────────────────────────────────────────────


class TestClear:
    def test_clear_empties_all(self):
        s = Scheduler()
        s.enqueue(make_event())
        s.enqueue(make_event(EventType.SYSTEM_HEARTBEAT))
        s.clear()
        assert s.is_empty
