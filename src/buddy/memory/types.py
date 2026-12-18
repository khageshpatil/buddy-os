"""
Buddy Memory — Data Models and Types.

Defines the core data structures for memory subsystems in Buddy OS:

- ``MemoryType``: Taxonomy of the 9 memory subsystems
- ``Turn``: A single conversation message turn (working memory)
- ``Episode``: A timestamped conversation record (episodic memory)
- ``Fact``: An extracted knowledge record (semantic memory)
- ``SearchQuery``: Unified retrieval parameters
- ``SearchResult``: A single memory search hit

Note:
    Entity and Relationship graph primitives (for the Knowledge Graph)
    are deferred to Milestone 3+.

Architecture Reference:
    - Design Document §11: "Memory Architecture"
    - Cognitive Architecture §9: "Memory Usage Protocol"
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


class MemoryType(str, enum.Enum):
    """The 9 memory types supported by Buddy OS (Design Doc §11.1)."""

    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    PROCEDURAL = "procedural"
    KNOWLEDGE_GRAPH = "knowledge_graph"
    PROJECT = "project"
    PREFERENCE = "preference"
    RELATIONSHIP = "relationship"
    REFLECTION = "reflection"


@dataclass
class Turn:
    """A single conversation turn in working memory."""

    role: str  # "user", "assistant", "system", "tool"
    content: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    tokens: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    turn_id: str = field(default_factory=lambda: f"turn_{uuid.uuid4().hex[:12]}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "turn_id": self.turn_id,
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp.isoformat(),
            "tokens": self.tokens,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Turn:
        ts = data.get("timestamp")
        timestamp = (
            datetime.fromisoformat(ts) if isinstance(ts, str) else datetime.now(tz=timezone.utc)
        )
        return cls(
            role=data["role"],
            content=data["content"],
            timestamp=timestamp,
            tokens=data.get("tokens", 0),
            metadata=data.get("metadata", {}),
            turn_id=data.get("turn_id", f"turn_{uuid.uuid4().hex[:12]}"),
        )


@dataclass
class Episode:
    """An episodic memory record representing a conversation chunk or event."""

    summary: str
    turns: list[Turn] = field(default_factory=list)
    id: str = field(default_factory=lambda: f"ep_{uuid.uuid4().hex[:12]}")
    session_id: str = "default_session"
    importance: float = 0.5  # 0.0 to 1.0
    embedding: list[float] | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "summary": self.summary,
            "turns": [t.to_dict() for t in self.turns],
            "importance": self.importance,
            "embedding": self.embedding,
            "created_at": self.created_at.isoformat(),
            "tags": self.tags,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Episode:
        created = data.get("created_at")
        created_at = (
            datetime.fromisoformat(created)
            if isinstance(created, str)
            else datetime.now(tz=timezone.utc)
        )
        turns = [Turn.from_dict(t) for t in data.get("turns", [])]
        return cls(
            id=data.get("id", f"ep_{uuid.uuid4().hex[:12]}"),
            session_id=data.get("session_id", "default_session"),
            summary=data.get("summary", ""),
            turns=turns,
            importance=data.get("importance", 0.5),
            embedding=data.get("embedding"),
            created_at=created_at,
            tags=data.get("tags", []),
            metadata=data.get("metadata", {}),
        )


@dataclass
class Fact:
    """A semantic memory record representing extracted knowledge or preferences."""

    subject: str
    predicate: str
    object_val: str
    confidence: float = 1.0  # 0.0 to 1.0
    id: str = field(default_factory=lambda: f"fact_{uuid.uuid4().hex[:12]}")
    category: str = "general"  # "preference", "user_fact", "world_fact", etc.
    source_episode_id: str | None = None
    embedding: list[float] | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    access_count: int = 0
    last_accessed_at: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))

    @property
    def statement(self) -> str:
        return f"{self.subject} {self.predicate} {self.object_val}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "subject": self.subject,
            "predicate": self.predicate,
            "object_val": self.object_val,
            "confidence": self.confidence,
            "category": self.category,
            "source_episode_id": self.source_episode_id,
            "embedding": self.embedding,
            "created_at": self.created_at.isoformat(),
            "access_count": self.access_count,
            "last_accessed_at": self.last_accessed_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Fact:
        created_at = (
            datetime.fromisoformat(data["created_at"])
            if isinstance(data.get("created_at"), str)
            else datetime.now(tz=timezone.utc)
        )
        last_accessed_at = (
            datetime.fromisoformat(data["last_accessed_at"])
            if isinstance(data.get("last_accessed_at"), str)
            else datetime.now(tz=timezone.utc)
        )
        return cls(
            id=data.get("id", f"fact_{uuid.uuid4().hex[:12]}"),
            subject=data["subject"],
            predicate=data["predicate"],
            object_val=data["object_val"],
            confidence=data.get("confidence", 1.0),
            category=data.get("category", "general"),
            source_episode_id=data.get("source_episode_id"),
            embedding=data.get("embedding"),
            created_at=created_at,
            access_count=data.get("access_count", 0),
            last_accessed_at=last_accessed_at,
        )


@dataclass
class SearchQuery:
    """Unified memory search parameters."""

    query: str
    memory_types: list[MemoryType] = field(
        default_factory=lambda: [MemoryType.WORKING, MemoryType.EPISODIC, MemoryType.SEMANTIC]
    )
    limit: int = 10
    min_score: float = 0.0
    start_time: datetime | None = None
    end_time: datetime | None = None
    tags: list[str] = field(default_factory=list)


@dataclass
class SearchResult:
    """Unified memory search hit."""

    memory_type: MemoryType
    item_id: str
    content: str
    score: float  # Similarity or relevance score (0.0 to 1.0)
    metadata: dict[str, Any] = field(default_factory=dict)
