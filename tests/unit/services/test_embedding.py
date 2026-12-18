"""
Unit tests for buddy.services.embedding — EmbeddingService.
"""

from __future__ import annotations

import numpy as np
import pytest

from buddy.services.embedding import EmbeddingService, _hash_embed, get_embedding_service


class TestHashEmbed:
    def test_deterministic(self):
        v1 = _hash_embed("hello world", dim=384)
        v2 = _hash_embed("hello world", dim=384)
        assert np.array_equal(v1, v2)
        assert len(v1) == 384

    def test_different_inputs_produce_different_vectors(self):
        v1 = _hash_embed("apple", dim=384)
        v2 = _hash_embed("banana", dim=384)
        assert not np.array_equal(v1, v2)

    def test_unit_normalised(self):
        v = _hash_embed("test text", dim=384)
        norm = np.linalg.norm(v)
        assert pytest.approx(norm, abs=1e-5) == 1.0


class TestEmbeddingService:
    @pytest.mark.asyncio
    async def test_fallback_to_hash(self):
        # Force hash provider only
        svc = EmbeddingService(providers=["hash"])
        vec = await svc.embed("hello buddy")
        assert isinstance(vec, np.ndarray)
        assert len(vec) == 384
        assert pytest.approx(np.linalg.norm(vec), abs=1e-5) == 1.0

    @pytest.mark.asyncio
    async def test_embed_empty_text_raises(self):
        svc = EmbeddingService(providers=["hash"])
        with pytest.raises(ValueError, match="Cannot embed empty text"):
            await svc.embed("   ")

    @pytest.mark.asyncio
    async def test_embed_batch(self):
        svc = EmbeddingService(providers=["hash"])
        vecs = await svc.embed_batch(["text one", "text two", "text three"])
        assert vecs.shape == (3, 384)
        for row in vecs:
            assert pytest.approx(np.linalg.norm(row), abs=1e-5) == 1.0

    @pytest.mark.asyncio
    async def test_embed_batch_empty_raises(self):
        svc = EmbeddingService(providers=["hash"])
        with pytest.raises(ValueError, match="Cannot embed empty batch"):
            await svc.embed_batch([])

    def test_singleton(self):
        svc1 = get_embedding_service()
        svc2 = get_embedding_service()
        assert svc1 is svc2
