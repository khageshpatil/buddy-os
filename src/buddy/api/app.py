"""
Buddy API — FastAPI application factory.

Usage::

    # Direct run (dev)
    uvicorn buddy.api.app:create_app --factory --reload

    # Production
    uvicorn buddy.api.app:create_app --factory --workers 1

The factory pattern allows:
- Clean test overrides (inject mock engine/memory)
- Multiple app instances in the same process (useful for testing)
- Explicit lifecycle management (lifespan context manager)

References:
    - docs/api/README.md
    - Design Document §9: "Service Responsibilities — API Gateway"
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from buddy.api.middleware import register_middleware
from buddy.api.routes import chat, goals, health, memory, voice
from buddy.logging import get_logger

log = get_logger(__name__)

_BUDDY_VERSION = "0.1.0"
_API_TITLE = "Buddy OS — Cognitive API"
_API_DESCRIPTION = """
The **Buddy OS Cognitive API** exposes the full cognitive loop over HTTP:

- **Chat** — Send messages, receive responses (sync or SSE streaming)
- **Memory** — Search and manage episodic/semantic/working memory
- **Goals** — Inspect active goals and execution plans
- **Voice** — Transcribe audio (STT), synthesise speech (TTS), real-time WebSocket voice conversation
- **Health** — Liveness/readiness probes for ops and desktop status bar

**Architecture**: Every request flows through the Router → Planner → LLM → Executor pipeline.
Fast, simple messages (~50ms) return immediately. Complex tasks are decomposed into
plans executed step-by-step with approval gates for high-risk actions.
"""


# ── Lifespan ──────────────────────────────────────────────────────────────


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup / shutdown lifecycle hook."""
    log.info("buddy_api.startup", version=_BUDDY_VERSION)
    yield
    log.info("buddy_api.shutdown")


# ── App Factory ───────────────────────────────────────────────────────────


def create_app(*, debug: bool = False) -> FastAPI:
    """
    Create and configure the Buddy FastAPI application.

    Args:
        debug: Enable debug mode (reload, verbose errors).

    Returns:
        Configured FastAPI instance.
    """
    app = FastAPI(
        title=_API_TITLE,
        description=_API_DESCRIPTION,
        version=_BUDDY_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=_lifespan,
        debug=debug,
    )

    # ── Middleware ────────────────────────────────────────────────────
    register_middleware(app)

    # ── Routes ───────────────────────────────────────────────────────
    app.include_router(health.router)
    app.include_router(chat.router)
    app.include_router(memory.router)
    app.include_router(goals.router)
    app.include_router(voice.router)

    # ── Root redirect ─────────────────────────────────────────────────
    @app.get("/", include_in_schema=False)
    async def root():
        return {
            "name": "Buddy OS Cognitive API",
            "version": _BUDDY_VERSION,
            "docs": "/docs",
            "health": "/v1/health",
        }

    log.debug(
        "buddy_api.configured",
        routes=[getattr(r, "path", type(r).__name__) for r in app.routes],
    )

    return app


# ── Default instance (for `uvicorn buddy.api.app:app`) ───────────────────
app = create_app()
