"""One stream of "what Buddy is doing", for the UI and for logs.

Anything in the voice layer can `bus.emit("kind", key=value, ...)`. Nothing has to be listening: events go
into a small ring buffer, and every subscriber (a dashboard, a log writer) gets its own queue. Emitting never
blocks and never raises, so instrumenting a hot path is safe.

Kinds: route (which path answered: fast-path or Claude), tokens (what a Claude reply cost), announce (a task
result or approval spoken directly), task (a worker task changed state), step (one tool call inside a task),
desktop (Buddy looked, clicked, typed, moved a window), state (listening / hearing / thinking / speaking),
heard (what the mic transcribed), latency (where the time went in one reply), level (mic loudness, never kept).
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from typing import Any

VOLATILE = {"level"}  # fires many times a second: delivered to subscribers, never kept in the buffer


class EventBus:
    def __init__(self, keep: int = 500) -> None:
        self._buf: deque[dict[str, Any]] = deque(maxlen=keep)
        self._subs: set[asyncio.Queue[dict[str, Any]]] = set()

    def emit(self, kind: str, /, **data: Any) -> dict[str, Any]:
        event = {**data, "t": time.time(), "kind": kind}  # a stray `kind=` in data can't clobber the kind
        if kind not in VOLATILE:
            self._buf.append(event)
        for q in list(self._subs):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:  # a stuck subscriber must not slow the voice loop
                self._subs.discard(q)
        return event

    def history(self, kind: str | None = None) -> list[dict[str, Any]]:
        return [e for e in self._buf if kind is None or e["kind"] == kind]

    def is_subscribed(self, q: asyncio.Queue[dict[str, Any]]) -> bool:
        return q in self._subs

    def subscribe(self, maxsize: int = 1000) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize)
        self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        self._subs.discard(q)


bus = EventBus()  # process-wide, like a logger
