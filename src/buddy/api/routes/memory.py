"""
Buddy API — Memory routes.

Endpoints:
    GET  /v1/memory/search   — Unified search across all memory types
    POST /v1/memory/turns    — Record a turn in working memory
    GET  /v1/memory/facts    — List semantic facts (with optional subject filter)
    GET  /v1/memory/episodes — List recent episodic memories
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request, status

from buddy.api.dependencies import MemoryDep
from buddy.api.schemas import (
    MemorySearchResponse,
    MemorySearchResult,
    RecordTurnRequest,
    RecordTurnResponse,
)
from buddy.logging import get_logger
from buddy.memory.types import SearchQuery

log = get_logger(__name__)

router = APIRouter(prefix="/v1/memory", tags=["memory"])


# ── GET /v1/memory/search ─────────────────────────────────────────────────


@router.get(
    "/search",
    response_model=MemorySearchResponse,
    summary="Search across all memory types",
)
async def search_memory(
    request: Request,
    memory: MemoryDep,
    q: str = Query(..., min_length=1, max_length=2000, description="Search query text."),
    limit: int = Query(default=10, ge=1, le=50),
) -> MemorySearchResponse:
    """
    Unified cross-memory search. Queries working, episodic, and semantic memory
    and returns ranked results.
    """
    request_id: str = getattr(request.state, "request_id", str(uuid.uuid4()))

    sq = SearchQuery(query=q, limit=limit)
    raw_results = memory.search(sq)

    results = [
        MemorySearchResult(
            memory_type=r.memory_type.value
            if hasattr(r.memory_type, "value")
            else str(r.memory_type),
            content=r.content,
            score=round(r.score, 4) if hasattr(r, "score") else 0.0,
            metadata=r.metadata if hasattr(r, "metadata") else {},
        )
        for r in raw_results
    ]

    return MemorySearchResponse(
        request_id=request_id,
        query=q,
        results=results,
        total=len(results),
    )


# ── POST /v1/memory/turns ─────────────────────────────────────────────────


@router.post(
    "/turns",
    response_model=RecordTurnResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a conversation turn in working memory",
)
async def record_turn(
    request: Request,
    body: RecordTurnRequest,
    memory: MemoryDep,
) -> RecordTurnResponse:
    """
    Manually record a conversation turn.
    Normally turns are recorded automatically by the chat endpoint.
    """
    request_id: str = getattr(request.state, "request_id", str(uuid.uuid4()))

    memory.record_turn(body.role, body.content, session_id=body.session_id)
    wm = memory.get_working_memory(body.session_id)

    return RecordTurnResponse(
        request_id=request_id,
        status="ok",
        total_turns=len(wm.turns),
    )


# ── GET /v1/memory/episodes ───────────────────────────────────────────────


@router.get(
    "/episodes",
    summary="List recent episodic memories",
)
async def list_episodes(
    request: Request,
    memory: MemoryDep,
    limit: int = Query(default=10, ge=1, le=100),
    tag: str | None = Query(default=None, description="Filter by tag."),
) -> dict:
    """Return recent episodes from episodic memory, optionally filtered by tag."""
    request_id: str = getattr(request.state, "request_id", str(uuid.uuid4()))

    episodes = memory.episodic.list_episodes(limit=limit, tag_filter=tag)
    return {
        "request_id": request_id,
        "episodes": [
            {
                "episode_id": ep.episode_id,
                "summary": ep.summary,
                "tags": ep.tags,
                "timestamp": ep.timestamp.isoformat()
                if hasattr(ep.timestamp, "isoformat")
                else str(ep.timestamp),
            }
            for ep in episodes
        ],
        "total": len(episodes),
    }


# ── GET /v1/memory/facts ──────────────────────────────────────────────────


@router.get(
    "/facts",
    summary="List semantic facts",
)
async def list_facts(
    request: Request,
    memory: MemoryDep,
    subject: str | None = Query(default=None, description="Filter by subject."),
    limit: int = Query(default=20, ge=1, le=200),
) -> dict:
    """Return facts from semantic memory, optionally filtered by subject."""
    request_id: str = getattr(request.state, "request_id", str(uuid.uuid4()))

    facts = memory.semantic.list_facts(subject_filter=subject, limit=limit)
    return {
        "request_id": request_id,
        "facts": [
            {
                "fact_id": f.fact_id,
                "subject": f.subject,
                "predicate": f.predicate,
                "obj": f.object,
                "confidence": f.confidence,
            }
            for f in facts
        ],
        "total": len(facts),
    }
