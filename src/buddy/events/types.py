"""
Buddy Events — Event Models and Taxonomy.

Every stimulus in Buddy OS is an event. This module defines:

- ``Priority``: The 4-level priority system (CRITICAL → IDLE)
- ``EventCategory``: Top-level event classification
- ``EventType``: Fully qualified event type strings
- ``Event``: The immutable Pydantic model carried through the bus

The event taxonomy is defined in the Kernel Specification §6.1.
Every event type has a default priority, but it can be overridden
at creation time.

Architecture Reference:
    - Kernel Spec §6: "Event Bus"
    - Kernel Principle K1: "Event Sovereignty"
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

# ── Priority Levels ───────────────────────────────────────────────────────


class Priority(int, enum.Enum):
    """
    Multi-level priority for the scheduler.

    Matches Kernel Spec §5.2 exactly:
    - CRITICAL (0): Processed immediately. User input, kernel events.
    - INTERACTIVE (1): Processed within 500ms. LLM calls, tool execution.
    - BACKGROUND (2): Processed when available. Memory, learning, reflection.
    - IDLE (3): Processed when idle. Health checks, cleanup.
    """

    CRITICAL = 0
    INTERACTIVE = 1
    BACKGROUND = 2
    IDLE = 3

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Priority):
            return NotImplemented
        return self.value < other.value

    def __le__(self, other: object) -> bool:
        if not isinstance(other, Priority):
            return NotImplemented
        return self.value <= other.value


# ── Event Categories ──────────────────────────────────────────────────────


class EventCategory(str, enum.Enum):
    """Top-level event classification from Kernel Spec §6.1."""

    USER_INPUT = "USER_INPUT"
    TOOL = "TOOL"
    COGNITIVE = "COGNITIVE"
    MEMORY = "MEMORY"
    WORLD = "WORLD"
    EXTERNAL = "EXTERNAL"
    SYSTEM = "SYSTEM"
    KERNEL = "KERNEL"
    TIMER = "TIMER"


# ── Event Types (Fully Qualified) ─────────────────────────────────────────

# Each constant is a dot-separated string: "CATEGORY.specific_type"
# These match the taxonomy in Kernel Spec §6.1 exactly.


class EventType(str, enum.Enum):
    """
    Complete event type taxonomy.

    Format: ``CATEGORY.specific_type``
    Each type has a default priority defined in ``DEFAULT_PRIORITIES``.
    """

    # ── USER_INPUT ────────────────────────────────────────────────────
    USER_INPUT_TEXT_MESSAGE = "USER_INPUT.text_message"
    USER_INPUT_VOICE_UTTERANCE = "USER_INPUT.voice_utterance"
    USER_INPUT_VOICE_BARGE_IN = "USER_INPUT.voice_barge_in"
    USER_INPUT_GUI_ACTION = "USER_INPUT.gui_action"
    USER_INPUT_COMMAND = "USER_INPUT.command"

    # ── TOOL ──────────────────────────────────────────────────────────
    TOOL_CALL_REQUESTED = "TOOL.tool_call_requested"
    TOOL_CALL_COMPLETED = "TOOL.tool_call_completed"
    TOOL_CALL_FAILED = "TOOL.tool_call_failed"
    TOOL_CALL_TIMEOUT = "TOOL.tool_call_timeout"

    # ── COGNITIVE ─────────────────────────────────────────────────────
    COGNITIVE_PLAN_CREATED = "COGNITIVE.plan_created"
    COGNITIVE_PLAN_STEP_COMPLETED = "COGNITIVE.plan_step_completed"
    COGNITIVE_PLAN_FAILED = "COGNITIVE.plan_failed"
    COGNITIVE_DECISION_MADE = "COGNITIVE.decision_made"
    COGNITIVE_CONTEXT_ASSEMBLED = "COGNITIVE.context_assembled"
    COGNITIVE_RESPONSE_GENERATED = "COGNITIVE.response_generated"

    # ── MEMORY ────────────────────────────────────────────────────────
    MEMORY_READ = "MEMORY.memory_read"
    MEMORY_WRITTEN = "MEMORY.memory_written"
    MEMORY_CONFLICT = "MEMORY.memory_conflict"
    MEMORY_CONSOLIDATION_COMPLETE = "MEMORY.consolidation_complete"

    # ── WORLD ─────────────────────────────────────────────────────────
    WORLD_ENVIRONMENT_CHANGED = "WORLD.environment_changed"
    WORLD_CALENDAR_EVENT = "WORLD.calendar_event"
    WORLD_NOTIFICATION_RECEIVED = "WORLD.notification_received"
    WORLD_DEVICE_STATE_CHANGED = "WORLD.device_state_changed"

    # ── EXTERNAL ──────────────────────────────────────────────────────
    EXTERNAL_WEBHOOK_RECEIVED = "EXTERNAL.webhook_received"
    EXTERNAL_SLACK_MESSAGE = "EXTERNAL.slack_message"
    EXTERNAL_GITHUB_EVENT = "EXTERNAL.github_event"
    EXTERNAL_EMAIL_RECEIVED = "EXTERNAL.email_received"

    # ── SYSTEM ────────────────────────────────────────────────────────
    SYSTEM_MODULE_STARTED = "SYSTEM.module_started"
    SYSTEM_MODULE_STOPPED = "SYSTEM.module_stopped"
    SYSTEM_MODULE_CRASHED = "SYSTEM.module_crashed"
    SYSTEM_RESOURCE_WARNING = "SYSTEM.resource_warning"
    SYSTEM_RESOURCE_CRITICAL = "SYSTEM.resource_critical"
    SYSTEM_HEARTBEAT = "SYSTEM.heartbeat"
    SYSTEM_HEALTH_CHECK = "SYSTEM.health_check"

    # ── KERNEL ────────────────────────────────────────────────────────
    KERNEL_BOOTING = "KERNEL.kernel_booting"
    KERNEL_READY = "KERNEL.kernel_ready"
    KERNEL_SHUTTING_DOWN = "KERNEL.kernel_shutting_down"
    KERNEL_RESUMED = "KERNEL.kernel_resumed"
    KERNEL_DEGRADED = "KERNEL.kernel_degraded"

    # ── TIMER ─────────────────────────────────────────────────────────
    TIMER_PERIODIC_TICK = "TIMER.periodic_tick"
    TIMER_DEADLINE_APPROACHING = "TIMER.deadline_approaching"
    TIMER_SCHEDULED_JOB = "TIMER.scheduled_job"

    @property
    def category(self) -> EventCategory:
        """Extract the top-level category from the event type."""
        return EventCategory(self.value.split(".")[0])

    @property
    def default_priority(self) -> Priority:
        """Return the default priority for this event type."""
        return DEFAULT_PRIORITIES[self]


# ── Default Priority Map ─────────────────────────────────────────────────

DEFAULT_PRIORITIES: dict[EventType, Priority] = {
    # USER_INPUT — all CRITICAL
    EventType.USER_INPUT_TEXT_MESSAGE: Priority.CRITICAL,
    EventType.USER_INPUT_VOICE_UTTERANCE: Priority.CRITICAL,
    EventType.USER_INPUT_VOICE_BARGE_IN: Priority.CRITICAL,
    EventType.USER_INPUT_GUI_ACTION: Priority.CRITICAL,
    EventType.USER_INPUT_COMMAND: Priority.CRITICAL,
    # TOOL — all INTERACTIVE
    EventType.TOOL_CALL_REQUESTED: Priority.INTERACTIVE,
    EventType.TOOL_CALL_COMPLETED: Priority.INTERACTIVE,
    EventType.TOOL_CALL_FAILED: Priority.INTERACTIVE,
    EventType.TOOL_CALL_TIMEOUT: Priority.INTERACTIVE,
    # COGNITIVE — all INTERACTIVE
    EventType.COGNITIVE_PLAN_CREATED: Priority.INTERACTIVE,
    EventType.COGNITIVE_PLAN_STEP_COMPLETED: Priority.INTERACTIVE,
    EventType.COGNITIVE_PLAN_FAILED: Priority.INTERACTIVE,
    EventType.COGNITIVE_DECISION_MADE: Priority.INTERACTIVE,
    EventType.COGNITIVE_CONTEXT_ASSEMBLED: Priority.INTERACTIVE,
    EventType.COGNITIVE_RESPONSE_GENERATED: Priority.INTERACTIVE,
    # MEMORY — mixed
    EventType.MEMORY_READ: Priority.INTERACTIVE,
    EventType.MEMORY_WRITTEN: Priority.BACKGROUND,
    EventType.MEMORY_CONFLICT: Priority.BACKGROUND,
    EventType.MEMORY_CONSOLIDATION_COMPLETE: Priority.IDLE,
    # WORLD — mostly BACKGROUND
    EventType.WORLD_ENVIRONMENT_CHANGED: Priority.BACKGROUND,
    EventType.WORLD_CALENDAR_EVENT: Priority.BACKGROUND,
    EventType.WORLD_NOTIFICATION_RECEIVED: Priority.BACKGROUND,
    EventType.WORLD_DEVICE_STATE_CHANGED: Priority.IDLE,
    # EXTERNAL — all BACKGROUND
    EventType.EXTERNAL_WEBHOOK_RECEIVED: Priority.BACKGROUND,
    EventType.EXTERNAL_SLACK_MESSAGE: Priority.BACKGROUND,
    EventType.EXTERNAL_GITHUB_EVENT: Priority.BACKGROUND,
    EventType.EXTERNAL_EMAIL_RECEIVED: Priority.BACKGROUND,
    # SYSTEM — mixed
    EventType.SYSTEM_MODULE_STARTED: Priority.IDLE,
    EventType.SYSTEM_MODULE_STOPPED: Priority.INTERACTIVE,
    EventType.SYSTEM_MODULE_CRASHED: Priority.CRITICAL,
    EventType.SYSTEM_RESOURCE_WARNING: Priority.INTERACTIVE,
    EventType.SYSTEM_RESOURCE_CRITICAL: Priority.CRITICAL,
    EventType.SYSTEM_HEARTBEAT: Priority.IDLE,
    EventType.SYSTEM_HEALTH_CHECK: Priority.IDLE,
    # KERNEL — all CRITICAL
    EventType.KERNEL_BOOTING: Priority.CRITICAL,
    EventType.KERNEL_READY: Priority.CRITICAL,
    EventType.KERNEL_SHUTTING_DOWN: Priority.CRITICAL,
    EventType.KERNEL_RESUMED: Priority.CRITICAL,
    EventType.KERNEL_DEGRADED: Priority.CRITICAL,
    # TIMER — mixed
    EventType.TIMER_PERIODIC_TICK: Priority.BACKGROUND,
    EventType.TIMER_DEADLINE_APPROACHING: Priority.INTERACTIVE,
    EventType.TIMER_SCHEDULED_JOB: Priority.BACKGROUND,
}

# Sanity check: every EventType must have a default priority
assert set(DEFAULT_PRIORITIES.keys()) == set(
    EventType
), "DEFAULT_PRIORITIES must cover every EventType"


# ── Event Model ───────────────────────────────────────────────────────────


def _generate_event_id() -> str:
    """Generate a globally unique event ID."""
    return f"evt_{uuid.uuid4().hex[:16]}"


def _utc_now() -> datetime:
    """Current UTC timestamp."""
    return datetime.now(tz=timezone.utc)


class Event(BaseModel):
    """
    Immutable event that flows through the Event Bus.

    Matches the event structure from Kernel Spec §6.2 exactly.
    Events are the ONLY way modules communicate (Kernel Principle K6).
    """

    model_config = {"frozen": True}

    # Identity
    id: str = Field(default_factory=_generate_event_id)
    type: EventType
    priority: Priority = Priority.INTERACTIVE  # overridden by factory methods

    # Routing
    source: str  # e.g., "surface.desktop", "module.planner"
    target: str | None = None  # None = broadcast, or specific module name

    # Content
    payload: dict[str, Any] = Field(default_factory=dict)

    # Timing
    timestamp: datetime = Field(default_factory=_utc_now)
    deadline: datetime | None = None  # None = no deadline

    # Tracing (Kernel Principle K5: Observable by Default)
    trace_id: str = Field(default_factory=lambda: f"trace_{uuid.uuid4().hex[:12]}")
    causation_id: str | None = None  # The event ID that caused this one

    # Retry
    retries: int = 0
    max_retries: int = 3

    @classmethod
    def create(
        cls,
        event_type: EventType,
        source: str,
        *,
        payload: dict[str, Any] | None = None,
        target: str | None = None,
        priority: Priority | None = None,
        trace_id: str | None = None,
        causation_id: str | None = None,
        deadline: datetime | None = None,
    ) -> Event:
        """
        Factory method for creating events with correct defaults.

        Priority defaults to the event type's default priority
        from the taxonomy (Kernel Spec §6.1).
        """
        return cls(
            type=event_type,
            priority=priority if priority is not None else event_type.default_priority,
            source=source,
            target=target,
            payload=payload or {},
            trace_id=trace_id or f"trace_{uuid.uuid4().hex[:12]}",
            causation_id=causation_id,
            deadline=deadline,
        )

    def with_retry(self) -> Event:
        """Return a copy of this event with incremented retry count."""
        return self.model_copy(update={"retries": self.retries + 1})

    @property
    def is_retriable(self) -> bool:
        """True if the event has retries remaining."""
        return self.retries < self.max_retries

    @property
    def category(self) -> EventCategory:
        """The top-level category of this event."""
        return self.type.category
