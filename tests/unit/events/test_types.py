"""Tests for buddy.events.types — Event models and taxonomy."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from buddy.events.types import (
    DEFAULT_PRIORITIES,
    Event,
    EventCategory,
    EventType,
    Priority,
)


class TestPriority:
    """Tests for the Priority enum."""

    def test_ordering(self):
        """CRITICAL < INTERACTIVE < BACKGROUND < IDLE (lower value = higher priority)."""
        assert Priority.CRITICAL < Priority.INTERACTIVE
        assert Priority.INTERACTIVE < Priority.BACKGROUND
        assert Priority.BACKGROUND < Priority.IDLE

    def test_values(self):
        assert Priority.CRITICAL.value == 0
        assert Priority.IDLE.value == 3

    def test_comparison_with_non_priority(self):
        assert Priority.CRITICAL.__lt__(42) is NotImplemented


class TestEventCategory:
    """Tests for EventCategory enum."""

    def test_all_categories_present(self):
        expected = {
            "USER_INPUT",
            "TOOL",
            "COGNITIVE",
            "MEMORY",
            "WORLD",
            "EXTERNAL",
            "SYSTEM",
            "KERNEL",
            "TIMER",
        }
        actual = {c.value for c in EventCategory}
        assert actual == expected


class TestEventType:
    """Tests for EventType enum and taxonomy."""

    def test_category_extraction(self):
        """EventType.category should return the correct EventCategory."""
        assert EventType.USER_INPUT_TEXT_MESSAGE.category == EventCategory.USER_INPUT
        assert EventType.TOOL_CALL_REQUESTED.category == EventCategory.TOOL
        assert EventType.COGNITIVE_PLAN_CREATED.category == EventCategory.COGNITIVE
        assert EventType.KERNEL_BOOTING.category == EventCategory.KERNEL

    def test_default_priority(self):
        """Every EventType has a default_priority property."""
        assert EventType.USER_INPUT_TEXT_MESSAGE.default_priority == Priority.CRITICAL
        assert EventType.TOOL_CALL_REQUESTED.default_priority == Priority.INTERACTIVE
        assert EventType.MEMORY_WRITTEN.default_priority == Priority.BACKGROUND
        assert EventType.SYSTEM_HEARTBEAT.default_priority == Priority.IDLE

    def test_all_types_have_default_priority(self):
        """Every EventType must be in DEFAULT_PRIORITIES."""
        for et in EventType:
            assert et in DEFAULT_PRIORITIES, f"{et} missing from DEFAULT_PRIORITIES"

    def test_user_input_all_critical(self):
        """All USER_INPUT events should be CRITICAL priority."""
        for et in EventType:
            if et.category == EventCategory.USER_INPUT:
                assert et.default_priority == Priority.CRITICAL, f"{et} should be CRITICAL"

    def test_kernel_all_critical(self):
        """All KERNEL events should be CRITICAL priority."""
        for et in EventType:
            if et.category == EventCategory.KERNEL:
                assert et.default_priority == Priority.CRITICAL, f"{et} should be CRITICAL"


class TestEvent:
    """Tests for the Event model."""

    def test_create_with_defaults(self):
        """Event.create should fill in defaults from the taxonomy."""
        event = Event.create(
            EventType.USER_INPUT_TEXT_MESSAGE,
            source="test",
            payload={"message": "hello"},
        )
        assert event.type == EventType.USER_INPUT_TEXT_MESSAGE
        assert event.priority == Priority.CRITICAL  # default for this type
        assert event.source == "test"
        assert event.payload == {"message": "hello"}
        assert event.target is None
        assert event.retries == 0
        assert event.max_retries == 3
        assert event.id.startswith("evt_")
        assert event.trace_id.startswith("trace_")

    def test_create_with_priority_override(self):
        """Priority can be explicitly overridden."""
        event = Event.create(
            EventType.MEMORY_WRITTEN,
            source="test",
            priority=Priority.CRITICAL,
        )
        assert event.priority == Priority.CRITICAL

    def test_create_with_target(self):
        """Events can be targeted to a specific subscriber."""
        event = Event.create(
            EventType.TOOL_CALL_REQUESTED,
            source="planner",
            target="mcp_host",
        )
        assert event.target == "mcp_host"

    def test_create_with_causation(self):
        """Events can reference the event that caused them."""
        cause = Event.create(EventType.USER_INPUT_TEXT_MESSAGE, source="user")
        effect = Event.create(
            EventType.COGNITIVE_PLAN_CREATED,
            source="planner",
            causation_id=cause.id,
            trace_id=cause.trace_id,
        )
        assert effect.causation_id == cause.id
        assert effect.trace_id == cause.trace_id

    def test_immutability(self):
        """Events should be frozen (immutable)."""
        event = Event.create(EventType.SYSTEM_HEARTBEAT, source="kernel")
        with pytest.raises(Exception):
            event.source = "hacked"  # type: ignore[misc]

    def test_with_retry(self):
        """with_retry should return a new event with incremented retries."""
        event = Event.create(EventType.TOOL_CALL_REQUESTED, source="test")
        retried = event.with_retry()
        assert retried.retries == 1
        assert event.retries == 0  # original unchanged
        assert retried.id == event.id  # same event

    def test_is_retriable(self):
        """is_retriable should respect max_retries."""
        event = Event.create(EventType.TOOL_CALL_REQUESTED, source="test")
        assert event.is_retriable is True

        exhausted = event
        for _ in range(3):
            exhausted = exhausted.with_retry()
        assert exhausted.is_retriable is False

    def test_category_property(self):
        """Event.category should delegate to EventType.category."""
        event = Event.create(EventType.MEMORY_WRITTEN, source="test")
        assert event.category == EventCategory.MEMORY

    def test_timestamp_is_utc(self):
        """Event timestamps should be UTC."""
        event = Event.create(EventType.SYSTEM_HEARTBEAT, source="test")
        assert event.timestamp.tzinfo == timezone.utc

    def test_unique_ids(self):
        """Every event should get a unique ID."""
        events = [Event.create(EventType.SYSTEM_HEARTBEAT, source="test") for _ in range(100)]
        ids = {e.id for e in events}
        assert len(ids) == 100

    def test_serialization_roundtrip(self):
        """Events should survive JSON serialization and deserialization."""
        event = Event.create(
            EventType.USER_INPUT_TEXT_MESSAGE,
            source="desktop",
            payload={"message": "test", "count": 42},
        )
        json_str = event.model_dump_json()
        restored = Event.model_validate_json(json_str)
        assert restored.id == event.id
        assert restored.type == event.type
        assert restored.payload == event.payload

    def test_deadline(self):
        """Events can have deadlines."""
        dl = datetime(2026, 12, 31, tzinfo=timezone.utc)
        event = Event.create(
            EventType.TIMER_DEADLINE_APPROACHING,
            source="scheduler",
            deadline=dl,
        )
        assert event.deadline == dl
