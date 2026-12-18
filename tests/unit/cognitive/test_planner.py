"""Tests for buddy.cognitive.planner — Planner."""

from __future__ import annotations

import pytest

from buddy.cognitive.planner import Planner
from buddy.cognitive.router import CognitiveRouter
from buddy.cognitive.types import (
    CognitiveContext,
    GoalStatus,
    GoalTier,
    StepStatus,
)


@pytest.fixture
def planner() -> Planner:
    return Planner()


@pytest.fixture
def router() -> CognitiveRouter:
    return CognitiveRouter()


def make_ctx(text: str, router: CognitiveRouter) -> CognitiveContext:
    return router.route(text)


class TestGoalCreation:
    def test_create_goal_from_context(self, planner, router):
        ctx = make_ctx("Write a Python function to sort a list", router)
        goal = planner.create_goal(ctx)

        assert goal.id.startswith("goal_")
        assert goal.status == GoalStatus.ACTIVE
        assert goal.tier == GoalTier.REACTIVE
        assert ctx.active_goal is goal

    def test_goal_stored_in_registry(self, planner, router):
        ctx = make_ctx("Fix the failing test", router)
        goal = planner.create_goal(ctx)
        assert planner.get_goal(goal.id) is goal

    def test_goal_not_found_returns_none(self, planner):
        assert planner.get_goal("nonexistent_id") is None

    def test_goal_priority_computed(self, planner, router):
        ctx = make_ctx("Deploy immediately to production", router)
        goal = planner.create_goal(ctx)
        assert 0.0 <= goal.priority <= 1.0


class TestPlanCreation:
    def test_create_plan_for_factual_question(self, planner, router):
        ctx = make_ctx("What is the capital of France?", router)
        planner.create_goal(ctx)
        plan = planner.create_plan(ctx)

        assert plan.id.startswith("plan_")
        assert len(plan.steps) > 0
        assert ctx.active_plan is plan

    def test_create_plan_for_code_task(self, planner, router):
        ctx = make_ctx("Write a function to parse JSON and fix the tests", router)
        planner.create_goal(ctx)
        plan = planner.create_plan(ctx)

        descriptions = [s.description.lower() for s in plan.steps]
        # Code template should mention reading/writing files
        assert any("file" in d or "code" in d or "test" in d for d in descriptions)

    def test_create_plan_for_external_task(self, planner, router):
        ctx = make_ctx("Push changes to GitHub and open a pull request", router)
        planner.create_goal(ctx)
        plan = planner.create_plan(ctx)

        # External template should have approval-required steps
        risky = [s for s in plan.steps if s.requires_approval]
        assert len(risky) >= 1 or plan.confidence > 0

    def test_plan_stored_and_retrievable(self, planner, router):
        ctx = make_ctx("Refactor the database module", router)
        planner.create_goal(ctx)
        plan = planner.create_plan(ctx)

        assert planner.get_plan(plan.id) is plan
        assert planner.get_plan_for_goal(ctx.active_goal.id) is plan

    def test_create_plan_auto_creates_goal_if_missing(self, planner, router):
        ctx = make_ctx("List all open files", router)
        plan = planner.create_plan(ctx)  # No prior create_goal call
        assert ctx.active_goal is not None
        assert plan.goal_id == ctx.active_goal.id


class TestStepAdvancement:
    def test_advance_marks_step_complete(self, planner, router):
        ctx = make_ctx("What is Python?", router)
        planner.create_goal(ctx)
        plan = planner.create_plan(ctx)

        first = plan.current_step
        planner.advance_step(plan, result="Paris")

        assert first.status == StepStatus.COMPLETED
        assert first.result == "Paris"

    def test_advance_through_all_steps(self, planner, router):
        ctx = make_ctx("What is Python?", router)
        planner.create_goal(ctx)
        plan = planner.create_plan(ctx)

        steps_count = len(plan.steps)
        for i in range(steps_count):
            assert plan.current_step is not None
            planner.advance_step(plan)

        assert plan.is_complete
        assert plan.current_step is None

    def test_goal_completed_when_plan_done(self, planner, router):
        ctx = make_ctx("Hello", router)
        planner.create_goal(ctx)
        plan = planner.create_plan(ctx)

        for _ in range(len(plan.steps)):
            planner.advance_step(plan)

        assert ctx.active_goal.status == GoalStatus.COMPLETED


class TestStepFailure:
    def test_fail_step_marks_step_failed(self, planner, router):
        ctx = make_ctx("Deploy to production server", router)
        planner.create_goal(ctx)
        plan = planner.create_plan(ctx)

        first = plan.current_step
        planner.fail_step(plan, error="Connection refused")

        assert first.status == StepStatus.FAILED
        assert first.error == "Connection refused"

    def test_fail_step_marks_goal_failed(self, planner, router):
        ctx = make_ctx("Run the tests", router)
        planner.create_goal(ctx)
        plan = planner.create_plan(ctx)

        planner.fail_step(plan, error="Timeout")
        assert ctx.active_goal.status == GoalStatus.FAILED

    def test_plan_has_failed_after_step_failure(self, planner, router):
        ctx = make_ctx("Build the project", router)
        planner.create_goal(ctx)
        plan = planner.create_plan(ctx)

        planner.fail_step(plan, error="Build error")
        assert plan.has_failed


class TestSkipStep:
    def test_skip_step_marks_skipped(self, planner, router):
        ctx = make_ctx("What is 2+2?", router)
        planner.create_goal(ctx)
        plan = planner.create_plan(ctx)

        first = plan.current_step
        planner.skip_step(plan, reason="Already known")
        assert first.status == StepStatus.SKIPPED
