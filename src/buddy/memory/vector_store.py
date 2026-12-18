"""
Buddy Memory — In-Process Vector Store.

A lightweight, dependency-free numpy-based vector store for semantic similarity
search. Designed for single-process use (no persistence); intended to be layered
on top of the episodic and semantic memory stores.

Design:
    - Stores (id, vector, metadata) triples in numpy arrays
    - Similarity: cosine (via dot product on pre-normalised unit vectors)
    - Search: brute-force O(n · d) — fast enough for <100k documents
    - Thread-safety: uses a simple in-process lock (single Python thread per store)
    - No external dependencies beyond numpy

Usage::

    store = VectorStore(dim=768)
    store.add("doc_1", vector, metadata={"text": "hello"})
    results = store.search(query_vector, top_k=5)
    # → list of VectorMatch(id, score, metadata)
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from buddy.logging import get_logger

log = get_logger(__name__)


@dataclass
class VectorMatch:
    """A single search result from the vector store."""

    id: str
    score: float  # Cosine similarity in [0, 1]
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return self.metadata.get("text", "")


class VectorStore:
    """
    In-process numpy vector store with cosine similarity search.

    Args:
        dim:       Embedding dimension. Must match vectors passed to add().
        capacity:  Initial numpy array capacity (auto-grows by doubling).
    """

    def __init__(self, dim: int, capacity: int = 256) -> None:
        self._dim = dim
        self._lock = threading.Lock()

        # Pre-allocate arrays for efficient growth
        self._ids: list[str] = []
        self._metadata: list[dict[str, Any]] = []
        self._matrix = np.zeros((capacity, dim), dtype=np.float32)
        self._size = 0
        self._capacity = capacity

    # ── Mutations ─────────────────────────────────────────────────────

    def add(
        self,
        doc_id: str,
        vector: np.ndarray,
        *,
        metadata: dict[str, Any] | None = None,
        overwrite: bool = False,
    ) -> None:
        """
        Add a document vector to the store.

        Args:
            doc_id:    Unique document identifier.
            vector:    Float32 array of shape (dim,). Will be L2-normalised.
            metadata:  Arbitrary metadata dict stored alongside the vector.
            overwrite: If True, replace existing entry with the same doc_id.

        Raises:
            ValueError: If vector dimension doesn't match the store's dim.
        """
        if len(vector) != self._dim:
            raise ValueError(f"Vector dimension mismatch: expected {self._dim}, got {len(vector)}.")

        vec = np.array(vector, dtype=np.float32)
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm

        with self._lock:
            # Check for duplicate
            if doc_id in self._ids:
                if overwrite:
                    idx = self._ids.index(doc_id)
                    self._matrix[idx] = vec
                    self._metadata[idx] = metadata or {}
                    log.debug("vector_store.updated", doc_id=doc_id)
                    return
                else:
                    log.debug("vector_store.duplicate_skipped", doc_id=doc_id)
                    return

            # Grow matrix if needed
            if self._size >= self._capacity:
                self._capacity *= 2
                new_matrix = np.zeros((self._capacity, self._dim), dtype=np.float32)
                new_matrix[: self._size] = self._matrix[: self._size]
                self._matrix = new_matrix

            self._matrix[self._size] = vec
            self._ids.append(doc_id)
            self._metadata.append(metadata or {})
            self._size += 1

        log.debug("vector_store.added", doc_id=doc_id, size=self._size)

    def remove(self, doc_id: str) -> bool:
        """
        Remove a document by ID. Returns True if found and removed.
        Uses O(n) shift — suitable for infrequent deletes.
        """
        with self._lock:
            if doc_id not in self._ids:
                return False
            idx = self._ids.index(doc_id)
            self._ids.pop(idx)
            self._metadata.pop(idx)
            # Shift matrix rows up
            self._matrix[idx : self._size - 1] = self._matrix[idx + 1 : self._size]
            self._matrix[self._size - 1] = 0
            self._size -= 1
        log.debug("vector_store.removed", doc_id=doc_id)
        return True

    # ── Queries ───────────────────────────────────────────────────────

    def search(
        self,
        query_vector: np.ndarray,
        *,
        top_k: int = 5,
        min_score: float = 0.0,
    ) -> list[VectorMatch]:
        """
        Find the top-k most similar documents.

        Args:
            query_vector: Float32 array of shape (dim,). Will be normalised.
            top_k:        Maximum number of results to return.
            min_score:    Minimum cosine similarity threshold (0–1).

        Returns:
            List of VectorMatch ordered by descending similarity score.
        """
        if self._size == 0:
            return []

        q = np.array(query_vector, dtype=np.float32)
        norm = np.linalg.norm(q)
        if norm > 0:
            q = q / norm

        with self._lock:
            active = self._matrix[: self._size]
            scores = active @ q  # cosine similarity (vectors are pre-normalised)
            ids_snapshot = list(self._ids)
            meta_snapshot = list(self._metadata)

        # Top-k selection (partial sort is faster for large n)
        k = min(top_k, self._size)
        if k == 0:
            return []

        top_indices = np.argpartition(scores, -k)[-k:]
        top_indices = top_indices[np.argsort(scores[top_indices])[::-1]]

        results = []
        for idx in top_indices:
            score = float(scores[idx])
            if score < min_score:
                continue
            results.append(
                VectorMatch(
                    id=ids_snapshot[idx],
                    score=score,
                    metadata=meta_snapshot[idx],
                )
            )
        return results

    def get(self, doc_id: str) -> np.ndarray | None:
        """Return the stored vector for a given doc_id, or None if not found."""
        with self._lock:
            if doc_id not in self._ids:
                return None
            idx = self._ids.index(doc_id)
            return self._matrix[idx].copy()

    # ── Introspection ─────────────────────────────────────────────────

    @property
    def size(self) -> int:
        """Number of documents currently stored."""
        return self._size

    @property
    def dim(self) -> int:
        return self._dim

    def __len__(self) -> int:
        return self._size

    def __contains__(self, doc_id: str) -> bool:
        return doc_id in self._ids

    def clear(self) -> None:
        """Remove all documents from the store."""
        with self._lock:
            self._ids.clear()
            self._metadata.clear()
            self._matrix[:] = 0
            self._size = 0
        log.debug("vector_store.cleared")
