"""
Buddy API — Chat routes.

Endpoints:
    POST /v1/chat           — Synchronous chat completion
    POST /v1/chat/stream    — Streaming chat via Server-Sent Events
    POST /v1/chat/approve   — Resume a plan after approval gate
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from buddy.api.dependencies import EngineDep, MemoryDep
from buddy.api.schemas import (
    ApprovalRequest,
    ApprovalResponse,
    ChatRequest,
    ChatResponse,
)
from buddy.cognitive.types import CognitiveContext
from buddy.logging import get_logger

log = get_logger(__name__)

router = APIRouter(prefix="/v1/chat", tags=["chat"])

# In-memory store for active CognitiveContext objects keyed by session_id.
# In production this would be backed by Redis; for the API milestone,
# an in-process dict provides the correct semantics for single-instance deploys.
_session_contexts: dict[str, CognitiveContext] = {}


# ── POST /v1/chat ─────────────────────────────────────────────────────────


@router.post(
    "",
    response_model=ChatResponse,
    summary="Synchronous chat completion",
    description="Send a message and receive a complete response synchronously.",
    status_code=status.HTTP_200_OK,
)
async def chat(
    request: Request,
    body: ChatRequest,
    engine: EngineDep,
) -> ChatResponse:
    """
    Main chat endpoint — full cognitive loop (Router → Planner → LLM → Executor).

    For streaming responses use POST /v1/chat/stream.
    """
    request_id: str = getattr(request.state, "request_id", str(uuid.uuid4()))

    # Retrieve or create session context
    ctx = _session_contexts.get(body.session_id)

    try:
        result = await engine.process(
            body.message,
            session_id=body.session_id,
            ctx=ctx,
        )
    except Exception as exc:
        log.error("chat.process_error", error=str(exc), session_id=body.session_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Cognitive engine error: {exc}",
        ) from exc

    # Persist updated context for multi-turn continuity
    if result.awaiting_approval and result.goal_id:
        # Store so /approve can resume from the same context
        _session_contexts[body.session_id] = (
            engine._planner._goals.get(result.goal_id) and ctx or ctx
        )  # type: ignore[attr-defined]

    return ChatResponse(
        request_id=request_id,
        response=result.response,
        session_id=body.session_id,
        routing_decision=result.routing_decision.value,
        goal_id=result.goal_id,
        plan_id=result.plan_id,
        plan_progress=result.plan_progress,
        awaiting_approval=result.awaiting_approval,
        pending_step=result.pending_step,
        error=result.error,
        metadata=result.metadata,
    )


# ── POST /v1/chat/stream ──────────────────────────────────────────────────


@router.post(
    "/stream",
    summary="Streaming chat via Server-Sent Events",
    description="Stream response tokens using SSE. Use EventSource on the client.",
)
async def chat_stream(
    request: Request,
    body: ChatRequest,
    engine: EngineDep,
) -> StreamingResponse:
    """
    SSE streaming endpoint.

    Each event is a JSON-serialised StreamChunk:
        data: {"delta": "...", "done": false}

    Final event:
        data: {"delta": "", "done": true}
    """
    import json

    async def event_generator() -> AsyncIterator[str]:
        try:
            async for chunk in engine.stream(body.message, session_id=body.session_id):
                payload = json.dumps({"delta": chunk, "done": False})
                yield f"data: {payload}\n\n"
            # Done event
            yield f"data: {json.dumps({'delta': '', 'done': True})}\n\n"
        except Exception as exc:
            log.error("chat.stream_error", error=str(exc), session_id=body.session_id)
            payload = json.dumps({"delta": "", "done": True, "error": str(exc)})
            yield f"data: {payload}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# ── POST /v1/chat/approve ─────────────────────────────────────────────────


@router.post(
    "/approve",
    response_model=ApprovalResponse,
    summary="Approve or cancel a pending high-risk step",
    description=(
        "When a plan reaches a HIGH or CRITICAL risk step it pauses and "
        "returns awaiting_approval=true. Call this endpoint to resume or cancel."
    ),
)
async def approve(
    request: Request,
    body: ApprovalRequest,
    engine: EngineDep,
    memory: MemoryDep,
) -> ApprovalResponse:
    request_id: str = getattr(request.state, "request_id", str(uuid.uuid4()))
    ctx = _session_contexts.get(body.session_id)

    if ctx is None or ctx.active_plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No active plan found for session '{body.session_id}'.",
        )

    if not body.approved:
        # Cancel: mark current step as failed, surface message
        plan = ctx.active_plan
        step = plan.current_step
        if step:
            engine._planner.fail_step(plan, error="Cancelled by user")  # type: ignore[attr-defined]
        _session_contexts.pop(body.session_id, None)
        return ApprovalResponse(
            request_id=request_id,
            status="cancelled",
            response="Step cancelled. The plan has been abandoned.",
        )

    # Approved — resume plan execution
    try:
        result = await engine.approve_step(ctx)
    except Exception as exc:
        log.error("approve.error", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if result.awaiting_approval:
        # Another high-risk step
        _session_contexts[body.session_id] = ctx
        return ApprovalResponse(
            request_id=request_id,
            status="awaiting_approval",
            response=result.response,
        )

    _session_contexts.pop(body.session_id, None)
    return ApprovalResponse(
        request_id=request_id,
        status="resumed",
        response=result.response,
        error=result.error,
    )
