"""
Buddy Events — In-Memory Event Bus.

The Event Bus is the central nervous system of Buddy OS. All inter-module
communication flows through it. Direct module-to-module references are
strictly forbidden (Kernel Principle K6: Isolation as Structure).

This module implements an in-memory pub/sub bus suitable for the modular
monolith. When Buddy evolves to extractable services, this can be replaced
with a NATS JetStream backend behind the same interface.

Features:
    - Topic-based subscriptions (exact match and wildcard ``CATEGORY.*``)
    - Targeted delivery (``event.target`` routes to a specific subscriber)
    - Dead Letter Queue for failed deliveries
    - Backpressure via per-subscriber queue depth limits
    - Async handler support
    - Event history for replay/debugging

Architecture Reference:
    - Kernel Spec §6: "Event Bus"
    - Kernel Spec §6.3: "Subscription Model"
    - Kernel Spec §6.4: "Backpressure"
    - Kernel Spec §6.5: "Dead Letter Queue"
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol, runtime_checkable

from buddy.events.types import Event
from buddy.logging import get_logger

log = get_logger(__name__)


# ── Types ─────────────────────────────────────────────────────────────────

# A handler is an async callable that accepts an Event.
EventHandler = Callable[[Event], Awaitable[None]]


@runtime_checkable
class EventBusProtocol(Protocol):
    """Interface for event bus implementations (in-memory, NATS, etc.)."""

    async def publish(self, event: Event) -> None: ...
    def subscribe(self, pattern: str, handler: EventHandler, *, subscriber_id: str) -> None: ...
    def unsubscribe(self, pattern: str, subscriber_id: str) -> None: ...


# ── Dead Letter Entry ─────────────────────────────────────────────────────


@dataclass(frozen=True)
class DeadLetterEntry:
    """An event that failed delivery after exhausting retries."""

    event: Event
    failure_reason: str
    failed_at: datetime
    subscriber_id: str


# ── Subscription ──────────────────────────────────────────────────────────


@dataclass
class Subscription:
    """A single subscription binding a pattern to a handler."""

    pattern: str  # "USER_INPUT.text_message" or "USER_INPUT.*"
    subscriber_id: str
    handler: EventHandler


# ── In-Memory Event Bus ──────────────────────────────────────────────────


# Backpressure constants (Kernel Spec §6.4)
_QUEUE_WARNING = 50
_QUEUE_CRITICAL = 100
_QUEUE_MAX = 200


class InMemoryEventBus:
    """
    In-memory event bus with topic-based pub/sub.

    Supports:
    - Exact match subscriptions: ``"USER_INPUT.text_message"``
    - Wildcard subscriptions: ``"USER_INPUT.*"``
    - Targeted delivery: events with ``target`` set are delivered only
      to the subscriber with that ``subscriber_id``
    - Dead Letter Queue for events that fail all retries
    - Event history for debugging (bounded FIFO)

    Thread-safety: This bus is designed for single-threaded asyncio usage.
    All publish/subscribe operations happen on the event loop.
    """

    def __init__(self, *, history_limit: int = 1000) -> None:
        # pattern → list of subscriptions
        self._subscriptions: dict[str, list[Subscription]] = defaultdict(list)
        # subscriber_id → pending event count (for backpressure)
        self._pending_counts: dict[str, int] = defaultdict(int)
        # Dead letter queue
        self._dlq: list[DeadLetterEntry] = []
        # Event history (bounded FIFO)
        self._history: list[Event] = []
        self._history_limit = history_limit
        # Metrics
        self._total_published = 0
        self._total_delivered = 0
        self._total_dead_lettered = 0

    # ── Publish ───────────────────────────────────────────────────────

    async def publish(self, event: Event) -> None:
        """
        Publish an event to all matching subscribers.

        If ``event.target`` is set, the event is delivered only to the
        subscriber with that ``subscriber_id``. Otherwise, all matching
        subscribers receive it.

        Failed deliveries are retried up to ``event.max_retries`` times.
        Events that exhaust retries are moved to the Dead Letter Queue.
        """
        self._total_published += 1
        self._record_history(event)

        # Find matching subscribers
        handlers = self._resolve_handlers(event)

        if not handlers:
            log.warning(
                "event.no_subscribers",
                event_id=event.id,
                event_type=event.type.value,
                target=event.target,
            )
            if event.target:
                # Targeted event with no matching subscriber → DLQ
                self._dead_letter(event, "no_subscriber", subscriber_id="<none>")
            return

        # Dispatch to all matched handlers
        for sub in handlers:
            await self._deliver(event, sub)

    async def _deliver(self, event: Event, sub: Subscription) -> None:
        """Deliver an event to a single subscriber with error handling."""
        # Backpressure check
        pending = self._pending_counts[sub.subscriber_id]
        if pending >= _QUEUE_MAX:
            log.error(
                "event.backpressure_max",
                subscriber_id=sub.subscriber_id,
                queue_depth=pending,
                event_type=event.type.value,
            )
            self._dead_letter(event, "queue_full", subscriber_id=sub.subscriber_id)
            return

        if pending >= _QUEUE_CRITICAL:
            log.warning(
                "event.backpressure_critical",
                subscriber_id=sub.subscriber_id,
                queue_depth=pending,
            )
        elif pending >= _QUEUE_WARNING:
            log.info(
                "event.backpressure_warning",
                subscriber_id=sub.subscriber_id,
                queue_depth=pending,
            )

        self._pending_counts[sub.subscriber_id] += 1
        try:
            await sub.handler(event)
            self._total_delivered += 1
            log.debug(
                "event.delivered",
                event_id=event.id,
                event_type=event.type.value,
                subscriber_id=sub.subscriber_id,
            )
        except Exception:
            log.exception(
                "event.handler_error",
                event_id=event.id,
                event_type=event.type.value,
                subscriber_id=sub.subscriber_id,
                retry=event.retries,
            )
            if event.is_retriable:
                # Schedule retry
                retried = event.with_retry()
                await self._deliver(retried, sub)
            else:
                self._dead_letter(event, "handler_error", subscriber_id=sub.subscriber_id)
        finally:
            self._pending_counts[sub.subscriber_id] = max(
                0, self._pending_counts[sub.subscriber_id] - 1
            )

    def _resolve_handlers(self, event: Event) -> list[Subscription]:
        """Find all subscriptions matching an event."""
        matched: list[Subscription] = []
        event_type_str = event.type.value  # e.g., "USER_INPUT.text_message"
        category_wildcard = f"{event.type.category.value}.*"  # e.g., "USER_INPUT.*"

        # Collect from exact match and wildcard
        for pattern in (event_type_str, category_wildcard):
            for sub in self._subscriptions.get(pattern, []):
                # If event has a target, only deliver to that subscriber
                if event.target and sub.subscriber_id != event.target:
                    continue
                matched.append(sub)

        return matched

    # ── Subscribe / Unsubscribe ───────────────────────────────────────

    def subscribe(
        self,
        pattern: str,
        handler: EventHandler,
        *,
        subscriber_id: str,
    ) -> None:
        """
        Subscribe to events matching a pattern.

        Args:
            pattern: Event type string or wildcard. Examples:
                ``"USER_INPUT.text_message"`` — exact match
                ``"USER_INPUT.*"`` — all USER_INPUT events
            handler: Async callable that receives the Event.
            subscriber_id: Unique identifier for this subscriber (usually module name).
        """
        sub = Subscription(pattern=pattern, subscriber_id=subscriber_id, handler=handler)
        self._subscriptions[pattern].append(sub)
        log.info(
            "event.subscribed",
            pattern=pattern,
            subscriber_id=subscriber_id,
        )

    def unsubscribe(self, pattern: str, subscriber_id: str) -> None:
        """Remove a subscription."""
        subs = self._subscriptions.get(pattern, [])
        self._subscriptions[pattern] = [s for s in subs if s.subscriber_id != subscriber_id]
        log.info(
            "event.unsubscribed",
            pattern=pattern,
            subscriber_id=subscriber_id,
        )

    def unsubscribe_all(self, subscriber_id: str) -> None:
        """Remove all subscriptions for a subscriber."""
        for pattern in list(self._subscriptions.keys()):
            self._subscriptions[pattern] = [
                s for s in self._subscriptions[pattern] if s.subscriber_id != subscriber_id
            ]

    # ── Dead Letter Queue ─────────────────────────────────────────────

    def _dead_letter(self, event: Event, reason: str, *, subscriber_id: str) -> None:
        """Move an event to the dead letter queue."""
        entry = DeadLetterEntry(
            event=event,
            failure_reason=reason,
            failed_at=datetime.now(tz=timezone.utc),
            subscriber_id=subscriber_id,
        )
        self._dlq.append(entry)
        self._total_dead_lettered += 1
        log.warning(
            "event.dead_lettered",
            event_id=event.id,
            event_type=event.type.value,
            reason=reason,
            subscriber_id=subscriber_id,
            dlq_size=len(self._dlq),
        )

    @property
    def dead_letter_queue(self) -> list[DeadLetterEntry]:
        """Read-only access to the DLQ."""
        return list(self._dlq)

    def drain_dead_letters(self) -> list[DeadLetterEntry]:
        """Remove and return all DLQ entries."""
        entries = list(self._dlq)
        self._dlq.clear()
        return entries

    # ── History ───────────────────────────────────────────────────────

    def _record_history(self, event: Event) -> None:
        """Record an event in the bounded history."""
        self._history.append(event)
        if len(self._history) > self._history_limit:
            self._history = self._history[-self._history_limit :]

    @property
    def history(self) -> list[Event]:
        """Read-only access to event history."""
        return list(self._history)

    # ── Metrics ───────────────────────────────────────────────────────

    @property
    def metrics(self) -> dict[str, int]:
        """Return bus metrics for observability."""
        return {
            "total_published": self._total_published,
            "total_delivered": self._total_delivered,
            "total_dead_lettered": self._total_dead_lettered,
            "dlq_size": len(self._dlq),
            "subscriber_count": sum(len(subs) for subs in self._subscriptions.values()),
        }

    # ── Lifecycle ─────────────────────────────────────────────────────

    async def shutdown(self) -> None:
        """Gracefully shut down the event bus."""
        log.info(
            "event_bus.shutdown",
            total_published=self._total_published,
            total_delivered=self._total_delivered,
            dlq_remaining=len(self._dlq),
        )
        self._subscriptions.clear()
        self._pending_counts.clear()
