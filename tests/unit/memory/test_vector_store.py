"""
Unit tests for buddy.memory.vector_store — VectorStore.
"""

from __future__ import annotations

import numpy as np
import pytest

from buddy.memory.vector_store import VectorStore


class TestVectorStore:
    def test_init(self):
        store = VectorStore(dim=128)
        assert store.dim == 128
        assert store.size == 0
        assert len(store) == 0

    def test_add_and_get(self):
        store = VectorStore(dim=4)
        v = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
        store.add("doc1", v, metadata={"text": "hello"})

        assert store.size == 1
        assert "doc1" in store
        retrieved = store.get("doc1")
        assert retrieved is not None
        assert np.allclose(retrieved, v)

    def test_add_dimension_mismatch_raises(self):
        store = VectorStore(dim=4)
        v = np.array([1.0, 0.0], dtype=np.float32)
        with pytest.raises(ValueError, match="Vector dimension mismatch"):
            store.add("doc1", v)

    def test_add_duplicate_without_overwrite_skips(self):
        store = VectorStore(dim=4)
        v1 = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
        v2 = np.array([0.0, 1.0, 0.0, 0.0], dtype=np.float32)

        store.add("doc1", v1, metadata={"val": 1})
        store.add("doc1", v2, metadata={"val": 2}, overwrite=False)

        assert store.size == 1
        assert np.allclose(store.get("doc1"), v1)

    def test_add_duplicate_with_overwrite(self):
        store = VectorStore(dim=4)
        v1 = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
        v2 = np.array([0.0, 1.0, 0.0, 0.0], dtype=np.float32)

        store.add("doc1", v1, metadata={"val": 1})
        store.add("doc1", v2, metadata={"val": 2}, overwrite=True)

        assert store.size == 1
        assert np.allclose(store.get("doc1"), v2)

    def test_search_cosine_similarity(self):
        store = VectorStore(dim=3)
        # Unit vectors along axes
        v_x = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        v_y = np.array([0.0, 1.0, 0.0], dtype=np.float32)
        v_diag = np.array([0.7071, 0.7071, 0.0], dtype=np.float32)

        store.add("x", v_x, metadata={"name": "X"})
        store.add("y", v_y, metadata={"name": "Y"})
        store.add("diag", v_diag, metadata={"name": "Diag"})

        # Search with query aligned to X
        results = store.search(v_x, top_k=3)
        assert len(results) == 3
        assert results[0].id == "x"
        assert pytest.approx(results[0].score, abs=1e-3) == 1.0
        assert results[1].id == "diag"
        assert pytest.approx(results[1].score, abs=1e-2) == 0.707

    def test_search_min_score_filter(self):
        store = VectorStore(dim=3)
        v_x = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        v_y = np.array([0.0, 1.0, 0.0], dtype=np.float32)

        store.add("x", v_x)
        store.add("y", v_y)

        # Minimum score 0.5 excludes orthogonal vector Y
        results = store.search(v_x, top_k=5, min_score=0.5)
        assert len(results) == 1
        assert results[0].id == "x"

    def test_remove(self):
        store = VectorStore(dim=2)
        v1 = np.array([1.0, 0.0], dtype=np.float32)
        v2 = np.array([0.0, 1.0], dtype=np.float32)

        store.add("a", v1)
        store.add("b", v2)
        assert store.size == 2

        removed = store.remove("a")
        assert removed is True
        assert store.size == 1
        assert "a" not in store
        assert "b" in store

    def test_remove_nonexistent_returns_false(self):
        store = VectorStore(dim=2)
        assert store.remove("nope") is False

    def test_clear(self):
        store = VectorStore(dim=2)
        v = np.array([1.0, 0.0], dtype=np.float32)
        store.add("a", v)
        store.add("b", v)

        store.clear()
        assert store.size == 0
        assert len(store) == 0
        assert "a" not in store

    def test_capacity_auto_growth(self):
        store = VectorStore(dim=2, capacity=2)
        v = np.array([1.0, 0.0], dtype=np.float32)
        for i in range(10):
            store.add(f"doc_{i}", v)

        assert store.size == 10
        assert len(store.search(v, top_k=10)) == 10
