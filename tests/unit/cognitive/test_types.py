"""Tests for buddy.cognitive.types — Core cognitive data models."""

from __future__ import annotations

import pytest

from buddy.cognitive.types import (
    CognitiveContext,
    Goal,
    GoalStatus,
    GoalTier,
    Plan,
    PlanStep,
    RiskLevel,
    RoutingDecision,
    StepStatus,
)


class TestRoutingDecision:
    def test_values(self):
        assert RoutingDecision.FAST_PATH.value == "fast_path"
        assert RoutingDecision.DELIBERATE_PATH.value == "deliberate_path"
        assert RoutingDecision.CLARIFY.value == "clarify"


class TestGoal:
    def test_defaults(self):
        g = Goal(title="Write unit tests")
        assert g.tier == GoalTier.REACTIVE
        assert g.status == GoalStatus.PROPOSED
        assert g.id.startswith("goal_")
        assert g.priority == 0.5

    def test_compute_priority(self):
        g = Goal(title="Fix bug", urgency=0.9, importance=0.8, risk=RiskLevel.LOW)
        p = g.compute_priority()
        assert 0.0 <= p <= 1.0
        assert p > 0.3  # high urgency + importance should score above baseline

    def test_priority_reduced_by_high_risk(self):
        g_low = Goal(title="A", urgency=0.8, importance=0.8, risk=RiskLevel.LOW)
        g_crit = Goal(title="B", urgency=0.8, importance=0.8, risk=RiskLevel.CRITICAL)
        g_low.compute_priority()
        g_crit.compute_priority()
        assert g_low.priority > g_crit.priority

    def test_to_dict(self):
        g = Goal(title="Test goal")
        d = g.to_dict()
        assert d["title"] == "Test goal"
        assert "id" in d
        assert "priority" in d
        assert "status" in d


class TestPlanStep:
    def test_defaults(self):
        s = PlanStep(description="Read the file")
        assert s.status == StepStatus.PENDING
        assert s.tool is None
        assert s.risk == RiskLevel.LOW
        assert not s.requires_approval

    def test_to_dict(self):
        s = PlanStep(description="Deploy", tool="terminal.run", risk=RiskLevel.HIGH)
        d = s.to_dict()
        assert d["description"] == "Deploy"
        assert d["tool"] == "terminal.run"
        assert d["risk"] == "high"


class TestPlan:
    def _make_plan(self, n: int = 3) -> Plan:
        steps = [PlanStep(description=f"Step {i}") for i in range(n)]
        return Plan(goal_id="goal_test", steps=steps)

    def test_current_step_is_first_pending(self):
        plan = self._make_plan(3)
        assert plan.current_step is plan.steps[0]

    def test_is_complete_when_all_done(self):
        plan = self._make_plan(2)
        plan.steps[0].status = StepStatus.COMPLETED
        plan.steps[1].status = StepStatus.COMPLETED
        assert plan.is_complete

    def test_has_failed_when_any_failed(self):
        plan = self._make_plan(2)
        plan.steps[0].status = StepStatus.FAILED
        assert plan.has_failed

    def test_progress_calculation(self):
        plan = self._make_plan(4)
        plan.steps[0].status = StepStatus.COMPLETED
        plan.steps[1].status = StepStatus.COMPLETED
        assert plan.progress == pytest.approx(0.5)

    def test_current_step_none_when_complete(self):
        plan = self._make_plan(1)
        plan.steps[0].status = StepStatus.COMPLETED
        assert plan.current_step is None

    def test_to_dict(self):
        plan = self._make_plan(2)
        d = plan.to_dict()
        assert d["goal_id"] == "goal_test"
        assert len(d["steps"]) == 2
        assert "progress" in d


class TestCognitiveContext:
    def test_defaults(self):
        ctx = CognitiveContext()
        assert ctx.session_id == "default_session"
        assert ctx.routing_decision is None
        assert ctx.intent is None
        assert ctx.active_plan is None

    def test_fields_assignable(self):
        ctx = CognitiveContext(session_id="s1", user_message="hello")
        ctx.routing_decision = RoutingDecision.FAST_PATH
        assert ctx.routing_decision == RoutingDecision.FAST_PATH
