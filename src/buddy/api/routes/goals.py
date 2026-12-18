"""
Buddy API — Goal and Plan routes.

Endpoints:
    GET /v1/goals              — List all active/completed goals
    GET /v1/goals/{goal_id}    — Get a specific goal
    GET /v1/goals/{goal_id}/plan — Get the plan for a goal
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Request, status

from buddy.api.dependencies import EngineDep
from buddy.api.schemas import GoalListResponse, GoalSummary, PlanDetailResponse, PlanStepSummary
from buddy.logging import get_logger

log = get_logger(__name__)

router = APIRouter(prefix="/v1/goals", tags=["goals"])


# ── GET /v1/goals ─────────────────────────────────────────────────────────


@router.get(
    "",
    response_model=GoalListResponse,
    summary="List all goals",
)
async def list_goals(
    request: Request,
    engine: EngineDep,
) -> GoalListResponse:
    """Return all goals in the planner registry (active, completed, failed)."""
    planner = engine._planner  # type: ignore[attr-defined]
    goals = list(planner._goals.values())  # type: ignore[attr-defined]

    summaries = []
    for goal in goals:
        plan_id = planner._goal_plans.get(goal.id)  # type: ignore[attr-defined]
        plan = planner._plans.get(plan_id) if plan_id else None  # type: ignore[attr-defined]
        summaries.append(
            GoalSummary(
                goal_id=goal.id,
                title=goal.title,
                status=goal.status.value,
                priority=round(goal.priority, 3),
                plan_id=plan_id,
                plan_progress=round(plan.progress, 2) if plan else 0.0,
            )
        )

    # Most recent first
    summaries.sort(key=lambda g: g.priority, reverse=True)

    return GoalListResponse(
        request_id=request_id,
        goals=summaries,
        total=len(summaries),
    )


# ── GET /v1/goals/{goal_id} ───────────────────────────────────────────────


@router.get(
    "/{goal_id}",
    response_model=GoalSummary,
    summary="Get a specific goal",
)
async def get_goal(
    goal_id: str,
    request: Request,
    engine: EngineDep,
) -> GoalSummary:
    """Return details for a single goal by ID."""
    request_id: str = getattr(request.state, "request_id", str(uuid.uuid4()))

    planner = engine._planner  # type: ignore[attr-defined]
    goal = planner._goals.get(goal_id)  # type: ignore[attr-defined]
    if not goal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Goal '{goal_id}' not found.",
        )

    plan_id = planner._goal_plans.get(goal_id)  # type: ignore[attr-defined]
    plan = planner._plans.get(plan_id) if plan_id else None  # type: ignore[attr-defined]

    return GoalSummary(
        goal_id=goal.id,
        title=goal.title,
        status=goal.status.value,
        priority=round(goal.priority, 3),
        plan_id=plan_id,
        plan_progress=round(plan.progress, 2) if plan else 0.0,
    )


# ── GET /v1/goals/{goal_id}/plan ──────────────────────────────────────────


@router.get(
    "/{goal_id}/plan",
    response_model=PlanDetailResponse,
    summary="Get the execution plan for a goal",
)
async def get_plan(
    goal_id: str,
    request: Request,
    engine: EngineDep,
) -> PlanDetailResponse:
    """Return the full plan with step-by-step breakdown for a goal."""
    request_id: str = getattr(request.state, "request_id", str(uuid.uuid4()))

    planner = engine._planner  # type: ignore[attr-defined]
    plan_id = planner._goal_plans.get(goal_id)  # type: ignore[attr-defined]
    if not plan_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No plan found for goal '{goal_id}'.",
        )

    plan = planner._plans.get(plan_id)  # type: ignore[attr-defined]
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found.")

    steps = [
        PlanStepSummary(
            step_id=step.id,
            description=step.description,
            tool=step.tool,
            status=step.status.value,
            risk=step.risk.value,
            requires_approval=step.requires_approval,
        )
        for step in plan.steps
    ]

    return PlanDetailResponse(
        request_id=request_id,
        plan_id=plan.id,
        goal_id=plan.goal_id,
        steps=steps,
        progress=round(plan.progress, 2),
        is_complete=plan.is_complete,
        has_failed=plan.has_failed,
    )
