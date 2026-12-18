"""
Buddy Memory — Episodic Memory Engine.

Episodic memory stores timestamped records of past interaction episodes,
allowing Buddy to search past experiences by similarity, recency, or topic.

Search Strategy (Milestone 8):
    - Vector similarity via in-process VectorStore when episodes are indexed
    - Keyword overlap fallback for unindexed queries or empty store
    - Hash embeddings are used synchronously (no async/network overhead)

Architecture Reference:
    - Design Document §11.1: "Episodic Memory (PostgreSQL + pgvector / SQLite)"
    - Design Document §11.2: "Memory Lifecycle"
"""

from __future__ import annotations

import json
from pathlib import Path

from buddy.kernel.errors import MemoryNotFoundError, MemoryStorageError
from buddy.logging import get_logger
from buddy.memory.types import Episode, MemoryType, SearchQuery, SearchResult
from buddy.memory.vector_store import VectorStore
from buddy.services.embedding import _hash_embed

log = get_logger(__name__)

_EMBED_DIM = 384  # Hash embedding dimension


def compute_keyword_similarity(text1: str, text2: str) -> float:
    """Simple term-overlap similarity score (0.0 to 1.0) for fallback vectorless search."""
    words1 = set(text1.lower().split())
    words2 = set(text2.lower().split())
    if not words1 or not words2:
        return 0.0
    intersection = words1.intersection(words2)
    union = words1.union(words2)
    return len(intersection) / len(union)


class EpisodicMemoryEngine:
    """
    In-Memory & File-backed Episodic Memory Store.

    Stores Episode records indexed by session ID, tags, and timestamp.
    Supports similarity search (vector cosine + keyword fallback), time range
    filtering, and importance decay.
    """

    def __init__(self, data_dir: Path | None = None) -> None:
        self._episodes: dict[str, Episode] = {}
        self._data_dir = data_dir
        self._vector_store: VectorStore = VectorStore(dim=_EMBED_DIM)

        if self._data_dir:
            self.load_from_disk()

    def _index_episode(self, episode: Episode) -> None:
        """Index an episode in the vector store using hash embedding."""
        try:
            vec = _hash_embed(episode.summary, dim=_EMBED_DIM)
            self._vector_store.add(
                episode.id,
                vec,
                metadata={"summary": episode.summary, "episode_id": episode.id},
                overwrite=True,
            )
        except Exception as exc:
            log.warning("episodic_memory.index_failed", episode_id=episode.id, error=str(exc))

    # ── Write Operations ──────────────────────────────────────────────

    def save_episode(self, episode: Episode) -> None:
        """Store or update an episode (and index it in the vector store)."""
        self._episodes[episode.id] = episode
        self._index_episode(episode)
        log.debug("episodic_memory.saved", episode_id=episode.id, summary=episode.summary)
        if self._data_dir:
            self.save_to_disk()

    def get_episode(self, episode_id: str) -> Episode:
        """Retrieve an episode by ID."""
        if episode_id not in self._episodes:
            raise MemoryNotFoundError(f"Episode {episode_id} not found")
        return self._episodes[episode_id]

    def delete_episode(self, episode_id: str) -> None:
        """Remove an episode by ID."""
        if episode_id in self._episodes:
            del self._episodes[episode_id]
            if self._data_dir:
                self.save_to_disk()

    # ── Search & Retrieval ────────────────────────────────────────────

    def search(self, query: SearchQuery) -> list[SearchResult]:
        """
        Search episodic memory using vector similarity (cosine) with tag and time filters.

        Falls back to keyword Jaccard similarity when the vector store is empty.
        Returns matching SearchResults sorted by score descending.
        """
        results: list[SearchResult] = []

        # Pre-filter episodes by time and tags
        candidates: list[Episode] = []
        for ep in self._episodes.values():
            if query.start_time and ep.created_at < query.start_time:
                continue
            if query.end_time and ep.created_at > query.end_time:
                continue
            if query.tags and not any(tag in ep.tags for tag in query.tags):
                continue
            candidates.append(ep)

        if not candidates:
            return []

        # Vector similarity when the store has indexed entries
        if query.query and self._vector_store.size > 0:
            q_vec = _hash_embed(query.query, dim=_EMBED_DIM)
            matches = {
                m.id: m.score for m in self._vector_store.search(q_vec, top_k=query.limit * 2)
            }

            for ep in candidates:
                vec_score = matches.get(ep.id, 0.0)
                # Blend vector similarity (80%) with importance (20%)
                score = (vec_score * 0.8) + (ep.importance * 0.2)
                if score >= query.min_score:
                    results.append(
                        SearchResult(
                            memory_type=MemoryType.EPISODIC,
                            item_id=ep.id,
                            content=ep.summary,
                            score=score,
                            metadata={
                                "session_id": ep.session_id,
                                "created_at": ep.created_at.isoformat(),
                                "importance": ep.importance,
                                "turn_count": len(ep.turns),
                                "search_method": "vector",
                            },
                        )
                    )
        else:
            # Keyword fallback
            for ep in candidates:
                score = 1.0
                if query.query:
                    score = compute_keyword_similarity(query.query, ep.summary)
                    score = (score * 0.7) + (ep.importance * 0.3)
                if score >= query.min_score:
                    results.append(
                        SearchResult(
                            memory_type=MemoryType.EPISODIC,
                            item_id=ep.id,
                            content=ep.summary,
                            score=score,
                            metadata={
                                "session_id": ep.session_id,
                                "created_at": ep.created_at.isoformat(),
                                "importance": ep.importance,
                                "turn_count": len(ep.turns),
                                "search_method": "keyword",
                            },
                        )
                    )

        results.sort(key=lambda r: r.score, reverse=True)
        return results[: query.limit]

    def list_by_session(self, session_id: str) -> list[Episode]:
        """Retrieve all episodes belonging to a specific session."""
        episodes = [ep for ep in self._episodes.values() if ep.session_id == session_id]
        episodes.sort(key=lambda e: e.created_at)
        return episodes

    def list_episodes(
        self,
        limit: int = 20,
        tag_filter: str | None = None,
    ) -> list[Episode]:
        """
        Return all episodes, optionally filtered by tag, sorted newest-first.

        Args:
            limit: Maximum number of episodes to return.
            tag_filter: If set, only return episodes that include this tag.

        Returns:
            List of Episode objects.
        """
        episodes = list(self._episodes.values())
        if tag_filter:
            episodes = [ep for ep in episodes if tag_filter in (ep.tags or [])]
        episodes.sort(key=lambda e: e.created_at, reverse=True)
        return episodes[:limit]

    # ── Disk Persistence ──────────────────────────────────────────────

    def save_to_disk(self) -> Path | None:
        if not self._data_dir:
            return None

        self._data_dir.mkdir(parents=True, exist_ok=True)
        path = self._data_dir / "episodic_memory.json"

        data = [ep.to_dict() for ep in self._episodes.values()]
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return path

    def load_from_disk(self) -> bool:
        if not self._data_dir:
            return False

        path = self._data_dir / "episodic_memory.json"
        if not path.exists():
            return False

        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            self._episodes = {ep_data["id"]: Episode.from_dict(ep_data) for ep_data in raw}
            # Re-index all loaded episodes into the vector store
            for ep in self._episodes.values():
                self._index_episode(ep)
            log.info("episodic_memory.loaded", count=len(self._episodes))
            return True
        except Exception as e:
            raise MemoryStorageError(f"Failed loading episodic memory: {e}") from e

    def clear(self) -> None:
        """Clear all stored episodes."""
        self._episodes.clear()
        if self._data_dir:
            path = self._data_dir / "episodic_memory.json"
            if path.exists():
                path.unlink()
