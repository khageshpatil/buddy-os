"""
Buddy Events — Event bus and event type definitions.

The Event Bus is the central communication backbone of Buddy.
All inter-module communication MUST flow through the Event Bus.
Direct module-to-module references are strictly forbidden.

Public API::

    from buddy.events import Event, EventType, Priority, EventCategory
    from buddy.events import InMemoryEventBus

References:
    - docs/architecture/kernel-specification.md (Section: Event Bus)
"""

from buddy.events.bus import InMemoryEventBus
from buddy.events.types import Event, EventCategory, EventType, Priority

__all__ = [
    "Event",
    "EventCategory",
    "EventType",
    "InMemoryEventBus",
    "Priority",
]
