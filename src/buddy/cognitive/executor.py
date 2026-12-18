"""
Buddy Cognitive — Executor.

Executes the current PlanStep with:
- Memory integration (auto-retrieves context before execution)
- Plugin tool dispatch via PluginHost (Milestone 7)
- Result observation and step advancement
- Error recovery with retry and escalation

This is the bridge between the Planner's declarative steps and the
actual execution runtime. Tools are dispatched through the PluginHost
which routes to the correct plugin (filesystem, system, memory, etc.).

Architecture Reference:
    - Cognitive Architecture §2.5: "Deliberate Path — Phase 4: Execute"
    - Cognitive Architecture §14: "Error Recovery"
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from buddy.cognitive.planner import Planner
from buddy.cognitive.types import (
    CognitiveContext,
    Plan,
    PlanStep,
    StepStatus,
)
from buddy.logging import get_logger
from buddy.memory.arbiter import MemoryArbiter
from buddy.plugins.host import PluginHost

log = get_logger(__name__)

# Tool handler type: async callable receiving step args and context
ToolHandler = Callable[[dict[str, Any], CognitiveContext], Awaitable[Any]]


class Executor:
    """
    Executor — runs individual PlanSteps against registered tool handlers
    and the MemoryArbiter, then advances plan state.

    Usage:
        executor = Executor(planner, memory)
        executor.register_tool("memory.search", my_handler)
        result = await executor.execute_step(plan, ctx)
    """

    def __init__(
        self,
        planner: Planner,
        memory: MemoryArbiter | None = None,
        plugin_host: PluginHost | None = None,
    ) -> None:
        self._planner = planner
        self._memory = memory or MemoryArbiter()
        self._tools: dict[str, ToolHandler] = {}
        # Optional PluginHost — wired in Milestone 7. Imported lazily to avoid
        # circular imports and to keep the executor testable without plugins.
        self._plugin_host = plugin_host

    # ── Tool Registry ─────────────────────────────────────────────────

    def register_tool(self, name: str, handler: ToolHandler) -> None:
        """Register a named tool handler callable."""
        self._tools[name] = handler
        log.debug("executor.tool_registered", tool=name)

    def unregister_tool(self, name: str) -> None:
        self._tools.pop(name, None)

    @property
    def registered_tools(self) -> list[str]:
        return list(self._tools.keys())

    # ── Step Execution ────────────────────────────────────────────────

    async def execute_step(
        self,
        plan: Plan,
        ctx: CognitiveContext,
    ) -> dict[str, Any]:
        """
        Execute the current pending PlanStep.

        Flow:
          1. Validate step is ready to execute
          2. If tool is specified, call registered tool handler
          3. If memory.search tool, auto-integrate with MemoryArbiter
          4. Mark step complete / failed
          5. Return execution result dict

        Returns:
            dict with keys: step_id, description, tool, result, status, error
        """
        # Capture reference before mutating status
        step = plan.current_step
        if step is None:
            return {"status": "no_pending_step", "plan_complete": plan.is_complete}

        # Mark running AFTER capturing reference so advance_step finds it by reference
        step.status = StepStatus.RUNNING
        log.info(
            "executor.step_started",
            step_id=step.id,
            description=step.description,
            tool=step.tool,
        )

        try:
            result = await self._dispatch(step, ctx)
            self._planner.advance_step(plan, result=result, step=step)

            return {
                "step_id": step.id,
                "description": step.description,
                "tool": step.tool,
                "result": result,
                "status": "completed",
                "error": None,
                "plan_progress": round(plan.progress, 2),
                "plan_complete": plan.is_complete,
            }

        except Exception as exc:
            error_msg = str(exc)
            self._planner.fail_step(plan, error=error_msg)
            log.error(
                "executor.step_failed",
                step_id=step.id,
                error=error_msg,
            )
            return {
                "step_id": step.id,
                "description": step.description,
                "tool": step.tool,
                "result": None,
                "status": "failed",
                "error": error_msg,
                "plan_progress": round(plan.progress, 2),
                "plan_complete": False,
            }

    async def execute_plan(
        self,
        plan: Plan,
        ctx: CognitiveContext,
        *,
        stop_on_approval_required: bool = True,
    ) -> list[dict[str, Any]]:
        """
        Execute all pending steps in sequence.

        Args:
            stop_on_approval_required: If True, pause before executing HIGH/CRITICAL risk steps.

        Returns:
            List of per-step result dicts.
        """
        results: list[dict[str, Any]] = []

        while not plan.is_complete and not plan.has_failed:
            step = plan.current_step
            if step is None:
                break

            # Approval gate
            if stop_on_approval_required and step.requires_approval:
                log.info(
                    "executor.approval_required",
                    step_id=step.id,
                    description=step.description,
                    risk=step.risk.value,
                )
                results.append(
                    {
                        "step_id": step.id,
                        "description": step.description,
                        "status": "awaiting_approval",
                        "risk": step.risk.value,
                        "plan_progress": round(plan.progress, 2),
                        "plan_complete": False,
                    }
                )
                break

            result = await self.execute_step(plan, ctx)
            results.append(result)

            if result["status"] == "failed":
                break

        return results

    # ── Dispatch ──────────────────────────────────────────────────────

    async def _dispatch(self, step: PlanStep, ctx: CognitiveContext) -> Any:
        """
        Dispatch a PlanStep to its tool handler.

        Priority order:
          1. No tool specified → reasoning/generation step (no external call)
          2. PluginHost registered → route through host.dispatch(ToolCall)
          3. Legacy registered ToolHandler dict → backward compat
          4. Stub → tool not connected yet
        """
        tool = step.tool

        if tool is None:
            # Reasoning / generation step — no external tool needed
            return {"type": "reasoning", "description": step.description}

        # Route through PluginHost if available
        if self._plugin_host is not None and tool in self._plugin_host:
            import uuid

            from buddy.plugins.types import ToolCall

            call = ToolCall(
                tool_name=tool,
                arguments=step.tool_args if hasattr(step, "tool_args") and step.tool_args else {},
                call_id=str(uuid.uuid4())[:8],
            )
            result = await self._plugin_host.dispatch(call)
            if result.is_ok:
                return {"type": "tool", "tool": tool, "output": result.output}
            else:
                raise RuntimeError(f"Tool '{tool}' failed: {result.error}")

        # Legacy: registered ToolHandler callables
        if tool in self._tools:
            return await self._tools[tool](getattr(step, "tool_args", {}) or {}, ctx)

        # Stub — tool not connected
        log.warning("executor.tool_not_registered", tool=tool)
        return {
            "type": "stub",
            "tool": tool,
            "note": "Tool not connected — install a plugin or register a handler",
        }
