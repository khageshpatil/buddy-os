"""
Buddy API — Pydantic request/response schemas.

All HTTP endpoint models live here. Keeps routes thin — they only handle
HTTP concerns (status codes, headers), not data shape.

Design rules:
- Every request schema validates at the edge; no raw dicts reach handlers.
- Response schemas include `request_id` for tracing and correlation.
- Enums are string-based for clean JSON serialisation.
- Optional fields use explicit None defaults (never implicit).

References:
    - docs/api/chat.md
    - Cognitive Architecture §2: "The Cognitive Loop"
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

# ── Shared ────────────────────────────────────────────────────────────────


class StatusEnum(str, Enum):
    OK = "ok"
    ERROR = "error"
    PENDING = "pending"
    AWAITING_APPROVAL = "awaiting_approval"


# ── Chat ──────────────────────────────────────────────────────────────────


class ChatRequest(BaseModel):
    """POST /v1/chat"""

    message: str = Field(..., min_length=1, max_length=32_000, description="User message text.")
    session_id: str = Field(default="default_session", description="Conversation session ID.")
    stream: bool = Field(default=False, description="If true, use Server-Sent Events instead.")

    model_config = {
        "json_schema_extra": {"example": {"message": "Hello Buddy!", "session_id": "user-abc"}}
    }


class ChatResponse(BaseModel):
    """Response for POST /v1/chat"""

    request_id: str
    response: str
    session_id: str
    routing_decision: str
    goal_id: str | None = None
    plan_id: str | None = None
    plan_progress: float = 0.0
    awaiting_approval: bool = False
    pending_step: str | None = None
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class StreamChunk(BaseModel):
    """Individual chunk in a streaming SSE response."""

    delta: str
    done: bool = False
    error: str | None = None


# ── Approval ──────────────────────────────────────────────────────────────


class ApprovalRequest(BaseModel):
    """POST /v1/chat/approve"""

    session_id: str = Field(..., description="Session that has an approval gate open.")
    approved: bool = Field(default=True, description="True to proceed, False to cancel.")


class ApprovalResponse(BaseModel):
    request_id: str
    status: str  # "resumed" | "cancelled"
    response: str | None = None
    error: str | None = None


# ── Memory ────────────────────────────────────────────────────────────────


class MemorySearchRequest(BaseModel):
    """GET /v1/memory — query body (also supports query params for simple GETs)."""

    query: str = Field(..., min_length=1, max_length=2000)
    limit: int = Field(default=10, ge=1, le=50)
    memory_types: list[str] = Field(
        default_factory=list,
        description="Filter by memory type: working, episodic, semantic. Empty = all.",
    )


class MemorySearchResult(BaseModel):
    memory_type: str
    content: str
    score: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class MemorySearchResponse(BaseModel):
    request_id: str
    query: str
    results: list[MemorySearchResult]
    total: int


class RecordTurnRequest(BaseModel):
    """POST /v1/memory/turns — manually record a turn."""

    session_id: str = Field(default="default_session")
    role: str = Field(..., description="user | assistant | system | tool")
    content: str = Field(..., min_length=1, max_length=32_000)


class RecordTurnResponse(BaseModel):
    request_id: str
    status: str
    total_turns: int


# ── Goals ─────────────────────────────────────────────────────────────────


class GoalSummary(BaseModel):
    goal_id: str
    title: str
    status: str
    priority: float
    plan_id: str | None = None
    plan_progress: float = 0.0


class GoalListResponse(BaseModel):
    request_id: str
    goals: list[GoalSummary]
    total: int


class PlanStepSummary(BaseModel):
    step_id: str
    description: str
    tool: str | None
    status: str
    risk: str
    requires_approval: bool


class PlanDetailResponse(BaseModel):
    request_id: str
    plan_id: str
    goal_id: str
    steps: list[PlanStepSummary]
    progress: float
    is_complete: bool
    has_failed: bool


# ── Health & Status ───────────────────────────────────────────────────────


class HealthResponse(BaseModel):
    status: str  # "ok" | "degraded" | "error"
    version: str
    uptime_seconds: float
    components: dict[str, str]  # component → status
