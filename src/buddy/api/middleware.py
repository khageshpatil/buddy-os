"""
Buddy API — Middleware stack.

Applied in order (outermost first):
1. CORSMiddleware        — allow browser clients on localhost
2. RequestIDMiddleware   — inject X-Request-ID into every request/response
3. RequestLoggingMiddleware — structured log for every request+response
4. TimingMiddleware      — add X-Process-Time header

Notes:
- No auth middleware in dev mode. Production adds an API key check here.
- Rate limiting is handled at the reverse proxy level (nginx / Caddy).
"""

from __future__ import annotations

import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from buddy.logging import get_logger

log = get_logger(__name__)


# ── Request ID ────────────────────────────────────────────────────────────


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Injects a unique X-Request-ID header into every request and response.
    If the client sends one we honour it; otherwise we generate a UUID4.
    """

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


# ── Request Logging ───────────────────────────────────────────────────────


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Structured log line for every HTTP request with method, path, status, and latency.
    Skips /health to avoid log spam in production.
    """

    async def dispatch(self, request: Request, call_next):
        start = time.monotonic()
        path = request.url.path

        try:
            response = await call_next(request)
        except Exception as exc:
            log.error(
                "api.request_error",
                method=request.method,
                path=path,
                error=str(exc),
                request_id=getattr(request.state, "request_id", "-"),
            )
            raise

        latency_ms = (time.monotonic() - start) * 1000
        if path != "/v1/health":
            log.info(
                "api.request",
                method=request.method,
                path=path,
                status=response.status_code,
                latency_ms=round(latency_ms, 1),
                request_id=getattr(request.state, "request_id", "-"),
            )
        return response


# ── Process Time ──────────────────────────────────────────────────────────


class TimingMiddleware(BaseHTTPMiddleware):
    """Add X-Process-Time header (milliseconds) to every response."""

    async def dispatch(self, request: Request, call_next):
        start = time.monotonic()
        response = await call_next(request)
        ms = round((time.monotonic() - start) * 1000, 2)
        response.headers["X-Process-Time"] = str(ms)
        return response


# ── Registration helper ───────────────────────────────────────────────────


def register_middleware(app: FastAPI, *, allow_origins: list[str] | None = None) -> None:
    """
    Attach all middleware to the FastAPI app in the correct order.
    Call this once from the app factory before adding routes.
    """
    origins = allow_origins or [
        "http://localhost",
        "http://localhost:3000",  # Next.js dev
        "http://localhost:5173",  # Vite dev
        "http://localhost:1420",  # Tauri desktop shell
        "tauri://localhost",  # Tauri production
    ]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Process-Time"],
    )
    app.add_middleware(TimingMiddleware)
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(RequestIDMiddleware)
