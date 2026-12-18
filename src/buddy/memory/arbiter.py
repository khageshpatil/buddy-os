"""
Buddy Memory — Unified Memory Arbiter.

The Memory Arbiter is the single entry-point facade for all memory operations in Buddy OS.
Components interact ONLY with the Arbiter — never directly with underlying memory backends.

Architecture Reference:
    - Cognitive Architecture §9.3: "The Memory Arbiter"
    - Design Document §11: "Memory Architecture"
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from buddy.logging import get_logger
from buddy.memory.context import ContextAssembler, ContextWindow
from buddy.memory.episodic import EpisodicMemoryEngine
from buddy.memory.semantic import SemanticMemoryEngine
from buddy.memory.types import Episode, Fact, MemoryType, SearchQuery, SearchResult, Turn
from buddy.memory.working import WorkingMemory

log = get_logger(__name__)


class MemoryArbiter:
    """
    Unified facade for Working, Episodic, and Semantic memory subsystems.

    Supports unified multi-type search, turn recording, session archival into episodes,
    fact recording with contradiction resolution, and context assembly.
    """

    def __init__(
        self,
        data_dir: Path | None = None,
        *,
        working_token_limit: int = 8000,
        context_budget_tokens: int = 16000,
    ) -> None:
        self.data_dir = data_dir
        self.working_memories: dict[str, WorkingMemory] = {}
        self.episodic = EpisodicMemoryEngine(data_dir=data_dir)
        self.semantic = SemanticMemoryEngine(data_dir=data_dir)
        self.assembler = ContextAssembler(max_context_budget_tokens=context_budget_tokens)
        self._working_token_limit = working_token_limit

    # ── Working Memory Access ─────────────────────────────────────────

    def get_working_memory(self, session_id: str = "default_session") -> WorkingMemory:
        """Get or create WorkingMemory for a session."""
        if session_id not in self.working_memories:
            self.working_memories[session_id] = WorkingMemory(
                session_id=session_id,
                max_token_limit=self._working_token_limit,
            )
        return self.working_memories[session_id]

    def record_turn(
        self,
        role: str,
        content: str,
        session_id: str = "default_session",
        *,
        metadata: dict[str, Any] | None = None,
    ) -> Turn:
        """Record a turn in working memory for the specified session."""
        wm = self.get_working_memory(session_id)
        turn = wm.add_turn(role, content, metadata=metadata)
        log.debug("memory_arbiter.turn_recorded", session_id=session_id, role=role)
        return turn

    # ── Session Archival to Episode ───────────────────────────────────

    def archive_session_to_episode(
        self,
        session_id: str = "default_session",
        summary: str = "",
        importance: float = 0.5,
        tags: list[str] | None = None,
    ) -> Episode:
        """
        Archive active working memory turns into an EpisodicMemory episode
        and clear working memory turns.
        """
        wm = self.get_working_memory(session_id)
        turns = wm.turns

        if not summary and turns:
            # Simple summary fallback
            first_msg = turns[0].content[:100]
            summary = f"Conversation in {session_id}: {first_msg}..."

        episode = Episode(
            session_id=session_id,
            summary=summary or "Session conversation",
            turns=turns,
            importance=importance,
            tags=tags or [],
        )

        self.episodic.save_episode(episode)
        wm.clear_turns()

        log.info(
            "memory_arbiter.session_archived",
            session_id=session_id,
            episode_id=episode.id,
            turns_count=len(turns),
        )
        return episode

    # ── Semantic Facts ────────────────────────────────────────────────

    def remember_fact(
        self,
        subject: str,
        predicate: str,
        object_val: str,
        category: str = "general",
        confidence: float = 1.0,
        source_episode_id: str | None = None,
    ) -> Fact:
        """Record a semantic fact with automatic contradiction resolution."""
        fact = Fact(
            subject=subject,
            predicate=predicate,
            object_val=object_val,
            category=category,
            confidence=confidence,
            source_episode_id=source_episode_id,
        )
        saved = self.semantic.add_fact(fact, resolve_contradictions=True)
        log.info(
            "memory_arbiter.fact_remembered",
            subject=subject,
            predicate=predicate,
            object=object_val,
            category=category,
        )
        return saved

    # ── Unified Search ────────────────────────────────────────────────

    def search(self, query: SearchQuery) -> list[SearchResult]:
        """
        Search across episodic and semantic memory types based on query parameters.
        """
        results: list[SearchResult] = []

        if MemoryType.EPISODIC in query.memory_types:
            results.extend(self.episodic.search(query))

        if MemoryType.SEMANTIC in query.memory_types:
            results.extend(self.semantic.search(query))

        # Sort combined results by score descending
        results.sort(key=lambda r: r.score, reverse=True)
        return results[: query.limit]

    # ── Context Assembly for Cognition ────────────────────────────────

    def assemble_context(
        self,
        session_id: str = "default_session",
        query_text: str = "",
        override_system_prompt: str | None = None,
    ) -> ContextWindow:
        """
        Build fully packed ContextWindow for session cognition by combining:
        1. User preferences from semantic memory
        2. Relevant episodic & semantic memories retrieved by query_text
        3. Active turns in working memory
        """
        wm = self.get_working_memory(session_id)

        # Retrieve user preferences
        preferences = self.semantic.list_by_category("preference")

        # Retrieve relevant memories if query provided
        retrieved: list[SearchResult] = []
        if query_text:
            search_q = SearchQuery(
                query=query_text,
                memory_types=[MemoryType.EPISODIC, MemoryType.SEMANTIC],
                limit=5,
            )
            retrieved = self.search(search_q)

        return self.assembler.assemble(
            working_memory=wm,
            retrieved_memories=retrieved,
            preferences=preferences,
            override_system_prompt=override_system_prompt,
        )

    # ── Maintenance & Reset ───────────────────────────────────────────

    def clear_all(self) -> None:
        """Clear all memory stores."""
        for wm in self.working_memories.values():
            wm.clear_all()
        self.working_memories.clear()
        self.episodic.clear()
        self.semantic.clear()
