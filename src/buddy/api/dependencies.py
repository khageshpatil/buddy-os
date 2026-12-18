"""
Buddy API — FastAPI dependency injection providers.

Uses FastAPI's dependency system (Depends) so every route gets fully
initialised, shared singletons injected without global state.

Singletons are cached at module level (effectively process-scoped):
- CognitiveEngine — one per process (holds router, planner, executor, LLM client)
- MemoryArbiter   — one per process, shared with CognitiveEngine
- Settings        — one per process

Session-scoped objects (e.g., per-session WorkingMemory) are accessed
through MemoryArbiter.get_working_memory(session_id).

Pattern: route → Depends(get_engine) → CognitiveEngine
"""

from __future__ import annotations

import time
from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from buddy.cognitive.engine import CognitiveEngine
from buddy.cognitive.llm import LLMClient
from buddy.config import Settings
from buddy.memory.arbiter import MemoryArbiter

# ── Process-level singletons ─────────────────────────────────────────────

_startup_time: float = time.monotonic()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached Settings instance (reads env vars once at startup)."""
    return Settings()


@lru_cache(maxsize=1)
def get_memory() -> MemoryArbiter:
    """Shared MemoryArbiter — one instance across all routes."""
    return MemoryArbiter()


@lru_cache(maxsize=1)
def get_llm_client() -> LLMClient:
    """Shared LLMClient — manages provider fallback chain and health state."""
    settings = get_settings()
    return LLMClient(settings=settings)


@lru_cache(maxsize=1)
def get_engine() -> CognitiveEngine:
    """
    Shared CognitiveEngine — wires memory + LLM + router + planner + executor.

    LLM-augmented features are enabled by default (can be overridden via Settings).
    """
    memory = get_memory()
    llm = get_llm_client()
    return CognitiveEngine(
        memory=memory,
        llm=llm,
        use_llm_for_unknown=True,
        use_llm_for_planning=True,
    )


def get_uptime() -> float:
    """Return seconds since the process started."""
    return time.monotonic() - _startup_time


# ── Type aliases for cleaner route signatures ─────────────────────────────

SettingsDep = Annotated[Settings, Depends(get_settings)]
MemoryDep = Annotated[MemoryArbiter, Depends(get_memory)]
EngineDep = Annotated[CognitiveEngine, Depends(get_engine)]
