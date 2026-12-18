"""
Buddy Kernel — Multi-Level Priority Queue Scheduler.

The scheduler determines the ORDER in which work is processed.
It does not execute work — the Executive Controller does that.

Implements Kernel Spec §5:
- 4 priority levels: CRITICAL, INTERACTIVE, BACKGROUND, IDLE
- FIFO within each level
- Aging to prevent starvation (BACKGROUND promoted after 30s)
- Deadline-aware promotion (items promoted when deadline < 2s away)
- Work-item metadata for observability

Architecture Reference:
    - Kernel Spec §5: "Scheduler"
    - Kernel Spec §5.2: "Priority Levels"
    - Kernel Spec §5.3: "Scheduling Algorithm"
    - Kernel Spec §5.5: "Scheduler Metrics"
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from buddy.events.types import Event, Priority
from buddy.kernel.errors import QueueFullError
from buddy.logging import get_logger

log = get_logger(__name__)


# ── Constants (from Kernel Spec §5.3) ─────────────────────────────────────

PROMOTION_THRESHOLD_SECONDS = 2.0  # Promote to INTERACTIVE if deadline < 2s away
MAX_STARVATION_SECONDS = 30.0  # BACKGROUND must be served at least once per 30s
DEFAULT_QUEUE_MAX_DEPTH = 1000  # Max items per priority level


# ── Work Item ─────────────────────────────────────────────────────────────


@dataclass
class WorkItem:
    """
    A unit of work in the scheduler queue.

    Wraps an Event with scheduling metadata: enqueue time,
    deadline, and the target module that should process it.
    """

    event: Event
    priority: Priority
    target_module: str | None  # None = determined by routing
    enqueued_at: float = field(default_factory=time.monotonic)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def age_seconds(self) -> float:
        """How long this item has been waiting."""
        return time.monotonic() - self.enqueued_at

    @property
    def deadline_seconds_remaining(self) -> float | None:
        """Seconds until the event's deadline, or None if no deadline."""
        if self.event.deadline is None:
            return None
        now = datetime.now(tz=timezone.utc)
        remaining = (self.event.deadline - now).total_seconds()
        return remaining

    @property
    def is_expired(self) -> bool:
        """True if the event's deadline has passed."""
        remaining = self.deadline_seconds_remaining
        return remaining is not None and remaining <= 0


# ── Scheduler ─────────────────────────────────────────────────────────────


class Scheduler:
    """
    Multi-level priority queue scheduler with aging and deadline promotion.

    The scheduler maintains 4 FIFO queues, one per priority level.
    The ``next()`` method returns the highest-priority work item,
    applying starvation prevention and deadline-based promotion.

    This class is NOT thread-safe. It is designed for single-threaded
    asyncio usage, driven by the Executive Controller.
    """

    def __init__(self, *, max_queue_depth: int = DEFAULT_QUEUE_MAX_DEPTH) -> None:
        self._queues: dict[Priority, deque[WorkItem]] = {
            Priority.CRITICAL: deque(),
            Priority.INTERACTIVE: deque(),
            Priority.BACKGROUND: deque(),
            Priority.IDLE: deque(),
        }
        self._max_depth = max_queue_depth

        # Track when each level was last served (for starvation detection)
        self._last_served: dict[Priority, float] = {p: time.monotonic() for p in Priority}

        # Metrics
        self._total_enqueued = 0
        self._total_dequeued = 0
        self._total_promoted = 0
        self._total_dropped = 0
        self._total_expired = 0
        self._starvation_events = 0

    # ── Enqueue ───────────────────────────────────────────────────────

    def enqueue(self, event: Event, *, target_module: str | None = None) -> WorkItem:
        """
        Add an event to the appropriate priority queue.

        Args:
            event: The event to schedule.
            target_module: Optional module name to route to.

        Returns:
            The created WorkItem.

        Raises:
            QueueFullError: If the target queue is at max depth.
        """
        priority = event.priority
        queue = self._queues[priority]

        if len(queue) >= self._max_depth:
            log.error(
                "scheduler.queue_full",
                priority=priority.name,
                queue_depth=len(queue),
                event_type=event.type.value,
            )
            raise QueueFullError(
                f"Queue {priority.name} is full ({self._max_depth} items)",
                details={"priority": priority.name, "event_type": event.type.value},
            )

        item = WorkItem(
            event=event,
            priority=priority,
            target_module=target_module or event.target,
        )
        queue.append(item)
        self._total_enqueued += 1

        log.debug(
            "scheduler.enqueued",
            event_id=event.id,
            event_type=event.type.value,
            priority=priority.name,
            queue_depth=len(queue),
        )

        return item

    # ── Dequeue (Scheduling Algorithm §5.3) ───────────────────────────

    def next(self) -> WorkItem | None:
        """
        Return the next work item according to the scheduling policy.

        Algorithm (Kernel Spec §5.3):
        1. Always serve CRITICAL first
        2. Promote deadline-approaching items
        3. Serve INTERACTIVE with starvation fairness
        4. Serve BACKGROUND
        5. Serve IDLE
        6. Return None if all queues empty

        Returns:
            The next WorkItem to process, or None if idle.
        """
        # 1. Always serve CRITICAL first
        item = self._dequeue_from(Priority.CRITICAL)
        if item is not None:
            return item

        # 2. Promote deadline-approaching items from lower queues
        self._promote_deadlines()

        # 3. Drop expired items from all queues
        self._drop_expired()

        # 4. Serve INTERACTIVE with starvation fairness
        if self._queues[Priority.INTERACTIVE]:
            # Check if BACKGROUND has been starved
            bg_age = time.monotonic() - self._last_served[Priority.BACKGROUND]
            if bg_age > MAX_STARVATION_SECONDS and self._queues[Priority.BACKGROUND]:
                self._starvation_events += 1
                log.info(
                    "scheduler.starvation_prevention",
                    bg_starvation_seconds=round(bg_age, 1),
                )
                item = self._dequeue_from(Priority.BACKGROUND)
                if item is not None:
                    return item

            item = self._dequeue_from(Priority.INTERACTIVE)
            if item is not None:
                return item

        # 5. Serve BACKGROUND
        item = self._dequeue_from(Priority.BACKGROUND)
        if item is not None:
            return item

        # 6. Serve IDLE
        item = self._dequeue_from(Priority.IDLE)
        if item is not None:
            return item

        return None

    def _dequeue_from(self, priority: Priority) -> WorkItem | None:
        """Dequeue from a specific priority level."""
        queue = self._queues[priority]
        if not queue:
            return None

        item = queue.popleft()
        self._total_dequeued += 1
        self._last_served[priority] = time.monotonic()

        log.debug(
            "scheduler.dequeued",
            event_id=item.event.id,
            priority=priority.name,
            wait_seconds=round(item.age_seconds, 3),
        )

        return item

    # ── Deadline Promotion ────────────────────────────────────────────

    def _promote_deadlines(self) -> None:
        """
        Promote items from BACKGROUND/IDLE to INTERACTIVE if their
        deadline is within PROMOTION_THRESHOLD_SECONDS.
        """
        for level in (Priority.BACKGROUND, Priority.IDLE):
            queue = self._queues[level]
            promoted: list[WorkItem] = []
            remaining: deque[WorkItem] = deque()

            for item in queue:
                remaining_secs = item.deadline_seconds_remaining
                if remaining_secs is not None and 0 < remaining_secs < PROMOTION_THRESHOLD_SECONDS:
                    promoted.append(item)
                else:
                    remaining.append(item)

            if promoted:
                self._queues[level] = remaining
                for item in promoted:
                    item.priority = Priority.INTERACTIVE
                    self._queues[Priority.INTERACTIVE].append(item)
                    self._total_promoted += 1
                    log.info(
                        "scheduler.promoted",
                        event_id=item.event.id,
                        from_level=level.name,
                        to_level="INTERACTIVE",
                        deadline_remaining=round(item.deadline_seconds_remaining or 0, 2),
                    )

    # ── Expired Item Cleanup ──────────────────────────────────────────

    def _drop_expired(self) -> None:
        """Remove items whose deadlines have already passed."""
        for level in Priority:
            queue = self._queues[level]
            before_count = len(queue)
            self._queues[level] = deque(item for item in queue if not item.is_expired)
            dropped = before_count - len(self._queues[level])
            if dropped > 0:
                self._total_expired += dropped
                log.warning(
                    "scheduler.expired_dropped",
                    priority=level.name,
                    dropped_count=dropped,
                )

    # ── Queue Inspection ──────────────────────────────────────────────

    @property
    def is_empty(self) -> bool:
        """True if all queues are empty."""
        return all(len(q) == 0 for q in self._queues.values())

    def depth(self, priority: Priority | None = None) -> int:
        """
        Get queue depth.

        Args:
            priority: Specific level, or None for total across all levels.
        """
        if priority is not None:
            return len(self._queues[priority])
        return sum(len(q) for q in self._queues.values())

    def peek(self, priority: Priority) -> WorkItem | None:
        """Look at the next item in a queue without removing it."""
        queue = self._queues[priority]
        return queue[0] if queue else None

    # ── Metrics (Kernel Spec §5.5) ────────────────────────────────────

    @property
    def metrics(self) -> dict[str, Any]:
        """Return scheduler metrics for observability."""
        now = time.monotonic()
        return {
            "total_enqueued": self._total_enqueued,
            "total_dequeued": self._total_dequeued,
            "total_promoted": self._total_promoted,
            "total_dropped": self._total_dropped,
            "total_expired": self._total_expired,
            "starvation_events": self._starvation_events,
            "queue_depths": {p.name: len(self._queues[p]) for p in Priority},
            "starvation_ages": {p.name: round(now - self._last_served[p], 1) for p in Priority},
        }

    # ── Lifecycle ─────────────────────────────────────────────────────

    def clear(self) -> None:
        """Clear all queues. Used during shutdown."""
        for q in self._queues.values():
            q.clear()
        log.info("scheduler.cleared")
