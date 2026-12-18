"""
Buddy API — Health routes.

Endpoints:
    GET /v1/health   — Liveness + readiness check with component breakdown
    GET /v1/version  — API version information
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from buddy.api.dependencies import MemoryDep, get_uptime
from buddy.api.schemas import HealthResponse
from buddy.logging import get_logger

log = get_logger(__name__)

_BUDDY_VERSION = "0.1.0"

router = APIRouter(tags=["health"])


@router.get(
    "/v1/health",
    response_model=HealthResponse,
    summary="Health and readiness check",
    description=(
        "Returns the health status of all Buddy components. "
        "Use this for liveness probes (K8s) and frontend status indicators."
    ),
)
async def health(
    request: Request,
    memory: MemoryDep,
) -> HealthResponse:
    """
    Component-level health check.

    Returns 200 with status='ok' when all components are operational.
    Returns 200 with status='degraded' when optional components are down
    (e.g., episodic storage unavailable but working memory fine).
    """
    components: dict[str, str] = {}
    overall = "ok"

    # Working memory
    try:
        memory.get_working_memory("__health_check__")
        components["working_memory"] = "ok"
    except Exception as exc:
        components["working_memory"] = f"error: {exc}"
        overall = "degraded"

    # Episodic memory
    try:
        memory.episodic.list_episodes(limit=1)
        components["episodic_memory"] = "ok"
    except Exception as exc:
        components["episodic_memory"] = f"error: {exc}"
        overall = "degraded"

    # Semantic memory
    try:
        memory.semantic.list_facts(limit=1)
        components["semantic_memory"] = "ok"
    except Exception as exc:
        components["semantic_memory"] = f"error: {exc}"
        overall = "degraded"

    return HealthResponse(
        status=overall,
        version=_BUDDY_VERSION,
        uptime_seconds=round(get_uptime(), 1),
        components=components,
    )


@router.get(
    "/v1/version",
    summary="API version",
)
async def version() -> dict:
    """Return the Buddy OS version and API version."""
    return {
        "buddy_version": _BUDDY_VERSION,
        "api_version": "v1",
        "milestone": "Milestone 5 — API Layer",
    }
