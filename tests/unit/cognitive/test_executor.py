"""Tests for buddy.cognitive.executor — Executor."""

from __future__ import annotations

import pytest

from buddy.cognitive.executor import Executor
from buddy.cognitive.planner import Planner
from buddy.cognitive.router import CognitiveRouter
from buddy.cognitive.types import (
    CognitiveContext,
    Plan,
    PlanStep,
    RiskLevel,
)
from buddy.memory.arbiter import MemoryArbiter


@pytest.fixture
def router() -> CognitiveRouter:
    return CognitiveRouter()


@pytest.fixture
def planner() -> Planner:
    return Planner()


@pytest.fixture
def memory() -> MemoryArbiter:
    return MemoryArbiter()


@pytest.fixture
def executor(planner, memory) -> Executor:
    return Executor(planner=planner, memory=memory)


def make_ctx_and_plan(
    text: str, router: CognitiveRouter, planner: Planner
) -> tuple[CognitiveContext, Plan]:
    ctx = router.route(text)
    planner.create_goal(ctx)
    plan = planner.create_plan(ctx)
    return ctx, plan


class TestToolRegistry:
    def test_register_and_list_tools(self, executor):
        async def my_tool(args, ctx):
            return "ok"

        executor.register_tool("my.tool", my_tool)
        assert "my.tool" in executor.registered_tools

    def test_unregister_tool(self, executor):
        async def my_tool(args, ctx):
            return "ok"

        executor.register_tool("my.tool", my_tool)
        executor.unregister_tool("my.tool")
        assert "my.tool" not in executor.registered_tools


class TestStepExecution:
    async def test_execute_reasoning_step(self, executor, router, planner):
        ctx, plan = make_ctx_and_plan("What is Python?", router, planner)

        result = await executor.execute_step(plan, ctx)
        assert result["status"] == "completed"
        assert result["step_id"] is not None

    async def test_execute_memory_search_step(self, planner, memory):
        # Seed some memory
        memory.remember_fact("Python", "is", "a programming language")

        # Executor wired with PluginHost so memory.search routes to real plugin
        from buddy.plugins import PluginHost

        host = PluginHost.create_default(memory=memory)
        executor = Executor(planner=planner, memory=memory, plugin_host=host)

        # Build a plan with a memory.search step (must include query in tool_args)
        plan = Plan(
            goal_id="goal_test",
            steps=[
                PlanStep(
                    description="Search memory",
                    tool="memory.search",
                    tool_args={"query": "Python programming"},
                ),
            ],
        )
        ctx = CognitiveContext(user_message="Python programming")

        result = await executor.execute_step(plan, ctx)
        assert result["status"] == "completed"
        # PluginHost routes memory.search → type="tool"
        assert result["result"]["type"] == "tool"

    async def test_execute_registered_tool(self, executor, planner):
        async def echo_tool(args, ctx):
            return {"echoed": args.get("msg", "hello")}

        executor.register_tool("echo", echo_tool)

        plan = Plan(
            goal_id="goal_test",
            steps=[
                PlanStep(description="Echo tool", tool="echo", tool_args={"msg": "world"}),
            ],
        )
        ctx = CognitiveContext(user_message="test")

        result = await executor.execute_step(plan, ctx)
        assert result["status"] == "completed"
        assert result["result"]["echoed"] == "world"

    async def test_execute_unregistered_tool_stubs(self, executor):
        plan = Plan(
            goal_id="goal_test",
            steps=[
                PlanStep(description="Unregistered tool", tool="filesystem.write"),
            ],
        )
        ctx = CognitiveContext(user_message="test")

        result = await executor.execute_step(plan, ctx)
        assert result["status"] == "completed"
        assert result["result"]["type"] == "stub"

    async def test_execute_failing_tool(self, executor):
        async def failing_tool(args, ctx):
            raise RuntimeError("Connection refused")

        executor.register_tool("bad.tool", failing_tool)

        plan = Plan(
            goal_id="goal_test",
            steps=[
                PlanStep(description="Failing step", tool="bad.tool"),
            ],
        )
        ctx = CognitiveContext(user_message="test")

        result = await executor.execute_step(plan, ctx)
        assert result["status"] == "failed"
        assert "Connection refused" in result["error"]

    async def test_no_pending_step_returns_gracefully(self, executor):
        plan = Plan(goal_id="goal_test", steps=[])
        ctx = CognitiveContext()
        result = await executor.execute_step(plan, ctx)
        assert result["status"] == "no_pending_step"
        assert result["plan_complete"] is True


class TestFullPlanExecution:
    async def test_execute_full_plan(self, executor, router, planner):
        ctx, plan = make_ctx_and_plan("What is Python?", router, planner)
        results = await executor.execute_plan(plan, ctx)

        assert len(results) > 0
        assert all(r["status"] in ("completed", "awaiting_approval") for r in results)
        assert plan.is_complete or any(r["status"] == "awaiting_approval" for r in results)

    async def test_plan_stops_on_approval_gate(self, executor, planner):
        """Plans with HIGH risk steps pause awaiting user approval."""
        plan = Plan(
            goal_id="g1",
            steps=[
                PlanStep(description="Safe step", tool=None),
                PlanStep(
                    description="Risky external action",
                    tool=None,
                    risk=RiskLevel.HIGH,
                    requires_approval=True,
                ),
            ],
        )
        ctx = CognitiveContext()

        results = await executor.execute_plan(plan, ctx, stop_on_approval_required=True)
        statuses = [r["status"] for r in results]
        assert "awaiting_approval" in statuses

    async def test_plan_stops_on_step_failure(self, executor):
        async def fail_tool(args, ctx):
            raise ValueError("Boom")

        executor.register_tool("fail.tool", fail_tool)
        plan = Plan(
            goal_id="g2",
            steps=[
                PlanStep(description="Step 1", tool=None),
                PlanStep(description="Step 2", tool="fail.tool"),
                PlanStep(description="Step 3", tool=None),
            ],
        )
        ctx = CognitiveContext()

        results = await executor.execute_plan(plan, ctx, stop_on_approval_required=False)
        statuses = [r["status"] for r in results]
        assert "failed" in statuses
        # Step 3 should not have been reached
        assert results[-1]["status"] == "failed"
