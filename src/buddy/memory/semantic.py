"""
Buddy Memory — Semantic Memory Engine.

Semantic memory stores extracted facts, user preferences, and world knowledge.
Supports automatic contradiction resolution (newer facts for the same subject + predicate
override or update older facts).

Search Strategy (Milestone 8):
    - Vector cosine similarity on fact statements (hash embedding, synchronous)
    - Confidence-weighted blending for final scores

Architecture Reference:
    - Design Document §11.1: "Semantic Memory (pgvector / SQLite)"
    - Design Document §11.3: "Phase 2: Contradiction resolution"
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from buddy.kernel.errors import MemoryNotFoundError, MemoryStorageError
from buddy.logging import get_logger
from buddy.memory.types import Fact, MemoryType, SearchQuery, SearchResult
from buddy.memory.vector_store import VectorStore
from buddy.services.embedding import _hash_embed

log = get_logger(__name__)

_EMBED_DIM = 384  # Hash embedding dimension


def compute_fact_similarity(query_text: str, fact: Fact) -> float:
    """Compute simple match score between query and fact statement/category."""
    q_words = set(query_text.lower().split())
    stmt_words = set(fact.statement.lower().split())
    if not q_words or not stmt_words:
        return 0.0
    overlap = len(q_words.intersection(stmt_words))
    return overlap / len(q_words)


class SemanticMemoryEngine:
    """
    Semantic Memory Engine storing structured facts and preferences.

    Provides conflict/contradiction resolution: if a new fact has the same
    subject and predicate as an existing fact, the existing fact is updated
    or superseded.

    Uses a VectorStore backed by hash embeddings for fast semantic similarity
    search without requiring a network embedding service.
    """

    def __init__(self, data_dir: Path | None = None) -> None:
        self._facts: dict[str, Fact] = {}
        self._data_dir = data_dir
        self._vector_store: VectorStore = VectorStore(dim=_EMBED_DIM)

        if self._data_dir:
            self.load_from_disk()

    def _index_fact(self, fact: Fact) -> None:
        """Index a fact's statement in the vector store."""
        try:
            vec = _hash_embed(fact.statement, dim=_EMBED_DIM)
            self._vector_store.add(
                fact.id,
                vec,
                metadata={"statement": fact.statement, "fact_id": fact.id},
                overwrite=True,
            )
        except Exception as exc:
            log.warning("semantic_memory.index_failed", fact_id=fact.id, error=str(exc))

    # ── Write Operations (with Contradiction Resolution) ──────────────

    def add_fact(self, fact: Fact, *, resolve_contradictions: bool = True) -> Fact:
        """
        Store a fact in semantic memory.

        Args:
            fact: Fact to store
            resolve_contradictions: If True, updates any existing fact with matching
                                    subject & predicate.

        Returns:
            The stored or updated Fact.
        """
        if resolve_contradictions:
            # Check for existing matching (subject, predicate)
            existing = self.find_fact_by_subject_predicate(fact.subject, fact.predicate)
            if existing:
                log.info(
                    "semantic_memory.contradiction_resolved",
                    subject=fact.subject,
                    predicate=fact.predicate,
                    old_value=existing.object_val,
                    new_value=fact.object_val,
                )
                existing.object_val = fact.object_val
                existing.confidence = fact.confidence
                existing.last_accessed_at = datetime.now(tz=timezone.utc)
                if fact.source_episode_id:
                    existing.source_episode_id = fact.source_episode_id
                if self._data_dir:
                    self.save_to_disk()
                return existing

        self._facts[fact.id] = fact
        self._index_fact(fact)
        log.debug("semantic_memory.added", fact_id=fact.id, statement=fact.statement)
        if self._data_dir:
            self.save_to_disk()
        return fact

    def get_fact(self, fact_id: str) -> Fact:
        """Get a fact by ID."""
        if fact_id not in self._facts:
            raise MemoryNotFoundError(f"Fact {fact_id} not found")
        fact = self._facts[fact_id]
        fact.access_count += 1
        fact.last_accessed_at = datetime.now(tz=timezone.utc)
        return fact

    def find_fact_by_subject_predicate(self, subject: str, predicate: str) -> Fact | None:
        """Lookup an existing fact matching subject and predicate (case-insensitive)."""
        sub_clean = subject.strip().lower()
        pred_clean = predicate.strip().lower()

        for fact in self._facts.values():
            if (
                fact.subject.strip().lower() == sub_clean
                and fact.predicate.strip().lower() == pred_clean
            ):
                return fact
        return None

    def delete_fact(self, fact_id: str) -> None:
        """Remove a fact by ID."""
        if fact_id in self._facts:
            del self._facts[fact_id]
            if self._data_dir:
                self.save_to_disk()

    # ── Search & Retrieval ────────────────────────────────────────────

    def search(self, query: SearchQuery) -> list[SearchResult]:
        """Search facts using vector cosine similarity with keyword fallback."""
        results: list[SearchResult] = []

        if not self._facts:
            return []

        if query.query and self._vector_store.size > 0:
            q_vec = _hash_embed(query.query, dim=_EMBED_DIM)
            matches = {
                m.id: m.score for m in self._vector_store.search(q_vec, top_k=query.limit * 2)
            }

            for fact in self._facts.values():
                kw_score = compute_fact_similarity(query.query, fact)
                vec_score = matches.get(fact.id, 0.0)
                # Hybrid score: keyword relevance (60%) + vector similarity (30%) + confidence (10%)
                score = (kw_score * 0.6) + (vec_score * 0.3) + (fact.confidence * 0.1)
                if score >= query.min_score:
                    results.append(
                        SearchResult(
                            memory_type=MemoryType.SEMANTIC,
                            item_id=fact.id,
                            content=fact.statement,
                            score=score,
                            metadata={
                                "subject": fact.subject,
                                "predicate": fact.predicate,
                                "object": fact.object_val,
                                "category": fact.category,
                                "confidence": fact.confidence,
                                "search_method": "hybrid",
                            },
                        )
                    )
        else:
            for fact in self._facts.values():
                score = 1.0
                if query.query:
                    score = compute_fact_similarity(query.query, fact)
                if score >= query.min_score:
                    results.append(
                        SearchResult(
                            memory_type=MemoryType.SEMANTIC,
                            item_id=fact.id,
                            content=fact.statement,
                            score=score,
                            metadata={
                                "subject": fact.subject,
                                "predicate": fact.predicate,
                                "object": fact.object_val,
                                "category": fact.category,
                                "confidence": fact.confidence,
                                "search_method": "keyword",
                            },
                        )
                    )

        results.sort(key=lambda r: r.score, reverse=True)
        return results[: query.limit]

    def list_by_category(self, category: str) -> list[Fact]:
        """List all facts matching a specific category (e.g. 'preference')."""
        return [f for f in self._facts.values() if f.category == category]

    def list_facts(
        self,
        subject_filter: str | None = None,
        limit: int = 50,
    ) -> list[Fact]:
        """
        Return all facts, optionally filtered by subject, sorted by confidence.

        Args:
            subject_filter: If set, only return facts whose subject matches (case-insensitive).
            limit: Maximum number of facts to return.

        Returns:
            List of Fact objects sorted by confidence descending.
        """
        facts = list(self._facts.values())
        if subject_filter:
            subject_lower = subject_filter.lower()
            facts = [f for f in facts if subject_lower in f.subject.lower()]
        facts.sort(key=lambda f: f.confidence, reverse=True)
        return facts[:limit]

    # ── Disk Persistence ──────────────────────────────────────────────

    def save_to_disk(self) -> Path | None:
        if not self._data_dir:
            return None

        self._data_dir.mkdir(parents=True, exist_ok=True)
        path = self._data_dir / "semantic_memory.json"

        data = [f.to_dict() for f in self._facts.values()]
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return path

    def load_from_disk(self) -> bool:
        if not self._data_dir:
            return False

        path = self._data_dir / "semantic_memory.json"
        if not path.exists():
            return False

        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            self._facts = {f_data["id"]: Fact.from_dict(f_data) for f_data in raw}
            # Re-index all facts in the vector store
            for fact in self._facts.values():
                self._index_fact(fact)
            log.info("semantic_memory.loaded", count=len(self._facts))
            return True
        except Exception as e:
            raise MemoryStorageError(f"Failed loading semantic memory: {e}") from e

    def clear(self) -> None:
        """Clear all stored facts."""
        self._facts.clear()
        if self._data_dir:
            path = self._data_dir / "semantic_memory.json"
            if path.exists():
                path.unlink()
