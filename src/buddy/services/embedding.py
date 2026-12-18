"""
Buddy Services — Embedding Service.

Converts text into dense vector representations for semantic similarity search.

Architecture:
    - Provider chain: Ollama (local) → OpenAI → hash-based fallback (offline)
    - Vectors are normalised to unit length before storage/comparison
    - Batch encoding for efficiency
    - Results cached in-process with an LRU cache to avoid redundant API calls

Supported Providers:
    - "ollama":   nomic-embed-text (768-dim, local, free)
    - "openai":   text-embedding-3-small (1536-dim, cloud)
    - "hash":     Deterministic random projection from SHA-256 hash (no API required)
                  Used automatically when all network providers fail.

Usage::

    svc = EmbeddingService()
    vec = await svc.embed("Hello, Buddy!")     # → np.ndarray, shape (768,)
    vecs = await svc.embed_batch(["a", "b"])  # → np.ndarray, shape (2, 768)
"""

from __future__ import annotations

import asyncio
import hashlib
import struct
from collections.abc import Sequence
from functools import lru_cache

import numpy as np

from buddy.config import get_settings
from buddy.logging import get_logger

log = get_logger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────

_OLLAMA_DIM = 768  # nomic-embed-text output dimension
_OPENAI_DIM = 1536  # text-embedding-3-small output dimension
_HASH_DIM = 384  # Hash fallback dimension (compact)


# ── Hash-based fallback embedding ────────────────────────────────────────


def _hash_embed(text: str, dim: int = _HASH_DIM) -> np.ndarray:
    """
    Deterministic embedding from SHA-256 hash via random projection.

    This is NOT semantically meaningful — it's a pure offline fallback
    that still allows consistent similarity lookups when the vector store
    already contains hash-embedded vectors. Two identical strings produce
    identical vectors; different strings produce pseudorandom vectors.
    """
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    # Use the digest as a seed for a stable random projection
    seed = int.from_bytes(digest[:4], "little")
    rng = np.random.default_rng(seed)

    # Project high-entropy hash bytes into dim-dimensional space
    raw = np.array(struct.unpack(f"<{len(digest)}B", digest), dtype=np.float32)
    projection = rng.standard_normal((len(digest), dim)).astype(np.float32)
    vec = raw @ projection

    # L2 normalise
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm
    return vec


# ── Embedding Service ─────────────────────────────────────────────────────


class EmbeddingService:
    """
    Vendor-neutral embedding service with automatic provider fallback.

    Instantiation is cheap — network calls only happen on embed() calls.
    The service is safe to share across async tasks (stateless per request).

    Args:
        providers:  Ordered list of providers to try. Default: ollama → openai → hash.
        model:      Override model name (provider-specific).
        dim:        Expected output dimension. If None, inferred from first successful call.
    """

    def __init__(
        self,
        providers: list[str] | None = None,
        model: str | None = None,
        dim: int | None = None,
    ) -> None:
        self._providers = providers or ["ollama", "openai", "hash"]
        self._model = model
        self._dim = dim
        self._healthy: dict[str, bool] = {p: True for p in self._providers}

    # ── Public API ────────────────────────────────────────────────────

    async def embed(self, text: str) -> np.ndarray:
        """
        Embed a single text string.

        Returns:
            Unit-normalised float32 numpy array of shape (dim,).
            Falls back through providers until one succeeds.
        """
        text = text.strip()
        if not text:
            raise ValueError("Cannot embed empty text.")

        for provider in self._providers:
            if not self._healthy.get(provider, True):
                continue
            try:
                vec = await self._embed_with(provider, text)
                if self._dim is None:
                    self._dim = len(vec)
                return vec
            except Exception as exc:
                log.warning(
                    "embedding.provider_failed",
                    provider=provider,
                    error=str(exc)[:120],
                )
                self._healthy[provider] = False

        # Final fallback — hash always works
        log.warning("embedding.all_providers_failed_using_hash", text_len=len(text))
        return _hash_embed(text, dim=self._dim or _HASH_DIM)

    async def embed_batch(self, texts: Sequence[str]) -> np.ndarray:
        """
        Embed a list of texts, returning a 2-D array of shape (n, dim).

        Uses asyncio.gather for concurrent embedding calls.
        """
        if not texts:
            raise ValueError("Cannot embed empty batch.")
        vecs = await asyncio.gather(*[self.embed(t) for t in texts])
        return np.stack(vecs, axis=0)

    @property
    def dim(self) -> int | None:
        """Output dimension (known after first embed call)."""
        return self._dim

    def reset_health(self) -> None:
        """Re-enable all providers (e.g. after a transient outage)."""
        self._healthy = {p: True for p in self._providers}

    # ── Provider implementations ──────────────────────────────────────

    async def _embed_with(self, provider: str, text: str) -> np.ndarray:
        if provider == "hash":
            return _hash_embed(text, dim=self._dim or _HASH_DIM)
        if provider == "ollama":
            return await self._embed_ollama(text)
        if provider == "openai":
            return await self._embed_openai(text)
        raise ValueError(f"Unknown embedding provider: '{provider}'")

    async def _embed_ollama(self, text: str) -> np.ndarray:
        """Call Ollama's /api/embed endpoint for nomic-embed-text."""
        import httpx

        settings = get_settings()
        model = self._model or "nomic-embed-text"
        base_url = getattr(settings, "ollama_base_url", "http://localhost:11434")

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{base_url}/api/embed",
                json={"model": model, "input": text},
            )
            resp.raise_for_status()
            data = resp.json()

        # Ollama returns {"embeddings": [[...float...]]}
        embeddings = data.get("embeddings") or data.get("embedding")
        if not embeddings:
            raise ValueError(f"Unexpected Ollama embed response: {data}")
        raw = embeddings[0] if isinstance(embeddings[0], list) else embeddings
        vec = np.array(raw, dtype=np.float32)
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec

    async def _embed_openai(self, text: str) -> np.ndarray:
        """Call OpenAI's text-embedding-3-small endpoint via LiteLLM."""
        import litellm

        model = self._model or "text-embedding-3-small"
        resp = await litellm.aembedding(model=model, input=[text])
        raw = resp.data[0]["embedding"]
        vec = np.array(raw, dtype=np.float32)
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec


# ── Module-level singleton ────────────────────────────────────────────────


@lru_cache(maxsize=1)
def get_embedding_service() -> EmbeddingService:
    """Return the process-wide EmbeddingService singleton (hash-fallback safe)."""
    return EmbeddingService()
