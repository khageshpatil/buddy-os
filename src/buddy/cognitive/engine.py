"""
Buddy Cognitive — Cognitive Engine (Top-Level Orchestrator).

The CognitiveEngine is the single entry point for all cognitive processing.
It wires together Router → Planner → LLM → Executor into the full cognitive loop.

Implements the dual-process architecture (Cognitive Architecture §2):

  Fast Path (System 1):
    Router → [memory lookup] → LLM completion → respond
    Target: <500ms to first token

  Deliberate Path (System 2):
    Router → Planner.create_goal → [LLM plan generation if UNKNOWN intent]
           → Planner.create_plan → Executor.execute_plan → LLM synthesis → respond

Usage::

    engine = CognitiveEngine()
    result = await engine.process("Hello, Buddy!")
    print(result.response)

Architecture Reference:
    - Cognitive Architecture §2: "The Cognitive Loop"
    - Cognitive Architecture §2.4: "Fast Path (System 1)"
    - Cognitive Architecture §2.5: "Deliberate Path (System 2)"
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from buddy.cognitive.executor import Executor
from buddy.cognitive.llm import LLMClient, ModelTier
from buddy.cognitive.planner import Planner
from buddy.cognitive.prompt import PromptBuilder
from buddy.cognitive.router import CognitiveRouter
from buddy.cognitive.types import (
    CognitiveContext,
    IntentCategory,
    Plan,
    PlanStep,
    RiskLevel,
    RoutingDecision,
)
from buddy.logging import get_logger
from buddy.memory.arbiter import MemoryArbiter

log = get_logger(__name__)


# ── Engine Result ─────────────────────────────────────────────────────────


@dataclass
class EngineResult:
    """Output of a single CognitiveEngine.process() call."""

    response: str  # Final text response for the user
    routing_decision: RoutingDecision
    session_id: str = "default_session"
    goal_id: str | None = None
    plan_id: str | None = None
    plan_progress: float = 0.0
    awaiting_approval: bool = False  # True if a HIGH-risk step needs user sign-off
    pending_step: str | None = None  # Description of step awaiting approval
    error: str | None = None
    metadata: dict = field(default_factory=dict)


# ── Cognitive Engine ──────────────────────────────────────────────────────


class CognitiveEngine:
    """
    The top-level cognitive orchestrator for Buddy OS.

    Wires: Router → Planner → LLM → Executor into a single process() call.

    Args:
        memory: Shared MemoryArbiter instance. Creates new if not provided.
        llm: LLMClient. Creates new if not provided.
        use_llm_for_unknown: If True, LLM classifies intents the router can't.
        use_llm_for_planning: If True, LLM generates plans for novel tasks.
    """

    def __init__(
        self,
        *,
        memory: MemoryArbiter | None = None,
        llm: LLMClient | None = None,
        use_llm_for_unknown: bool = True,
        use_llm_for_planning: bool = True,
    ) -> None:
        self._memory = memory or MemoryArbiter()
        self._llm = llm or LLMClient()
        self._router = CognitiveRouter()
        self._planner = Planner()
        self._executor = Executor(planner=self._planner, memory=self._memory)
        self._prompt = PromptBuilder(memory=self._memory)
        self._use_llm_unknown = use_llm_for_unknown
        self._use_llm_planning = use_llm_for_planning

    # ── Public API ────────────────────────────────────────────────────

    async def process(
        self,
        message: str,
        *,
        session_id: str = "default_session",
        ctx: CognitiveContext | None = None,
    ) -> EngineResult:
        """
        Process a user message through the full cognitive loop.

        Args:
            message: Raw user text.
            session_id: Conversation session identifier.
            ctx: Optional existing context to continue from.

        Returns:
            EngineResult with response text and execution metadata.
        """
        # ── Stage 1: Route ─────────────────────────────────────────────
        ctx = self._router.route(message, context=ctx)
        ctx.session_id = session_id

        # LLM-augmented intent classification for UNKNOWN intents
        if self._use_llm_unknown and ctx.intent and ctx.intent.category == IntentCategory.UNKNOWN:
            ctx = await self._llm_classify_intent(ctx)

        log.info(
            "engine.routed",
            decision=ctx.routing_decision.value,
            intent=ctx.intent.category.value if ctx.intent else "none",
            session_id=session_id,
        )

        # ── Stage 2: Dispatch by path ──────────────────────────────────
        if ctx.routing_decision == RoutingDecision.FAST_PATH:
            return await self._fast_path(ctx)

        if ctx.routing_decision == RoutingDecision.CLARIFY:
            return await self._clarify_path(ctx)

        if ctx.routing_decision in (RoutingDecision.DEFER, RoutingDecision.IGNORE):
            return EngineResult(
                response="Got it — I'll note that for later.",
                routing_decision=ctx.routing_decision,
                session_id=session_id,
            )

        # Default: DELIBERATE_PATH
        return await self._deliberate_path(ctx)

    async def stream(
        self,
        message: str,
        *,
        session_id: str = "default_session",
    ) -> AsyncIterator[str]:
        """
        Stream a Fast Path response token by token.
        Falls back to non-streaming for Deliberate Path (plan execution first).
        """
        ctx = self._router.route(message)
        ctx.session_id = session_id

        if ctx.routing_decision == RoutingDecision.FAST_PATH:
            system, messages = self._prompt.build_completion(ctx)
            async for chunk in self._llm.stream(
                messages,
                system=system,
                tier=ModelTier.FAST,
            ):
                yield chunk
        else:
            # Deliberate path: execute plan first, then yield full response
            result = await self._deliberate_path(ctx)
            yield result.response

    async def approve_step(
        self,
        ctx: CognitiveContext,
    ) -> EngineResult:
        """
        Resume plan execution after user has approved the pending HIGH-risk step.
        Skips the approval check and executes the next step.
        """
        if not ctx.active_plan:
            return EngineResult(
                response="No active plan to resume.",
                routing_decision=RoutingDecision.DELIBERATE_PATH,
                session_id=ctx.session_id,
            )

        step = ctx.active_plan.current_step
        if step and step.requires_approval:
            # Override approval requirement for this execution
            step.requires_approval = False

        results = await self._executor.execute_plan(
            ctx.active_plan,
            ctx,
            stop_on_approval_required=True,
        )
        return self._synthesize_result(ctx, results)

    # ── Private: Fast Path ────────────────────────────────────────────

    async def _fast_path(self, ctx: CognitiveContext) -> EngineResult:
        """
        System 1 path: single LLM call using FAST model tier.
        Memory is included via PromptBuilder.
        """
        system, messages = self._prompt.build_completion(ctx)
        tier = ModelTier.FAST if ctx.intent and ctx.intent.confidence >= 0.8 else ModelTier.STANDARD

        llm_response = await self._llm.complete(
            messages,
            system=system,
            tier=tier,
            max_tokens=512,
        )

        # Record turn in working memory
        self._memory.record_turn("user", ctx.user_message)
        self._memory.record_turn("assistant", llm_response.content)

        return EngineResult(
            response=llm_response.content,
            routing_decision=RoutingDecision.FAST_PATH,
            session_id=ctx.session_id,
            error=llm_response.error,
            metadata={
                "model": llm_response.model,
                "provider": llm_response.provider,
                "latency_ms": llm_response.latency_ms,
                "tokens": llm_response.total_tokens,
            },
        )

    # ── Private: Clarify Path ─────────────────────────────────────────

    async def _clarify_path(self, ctx: CognitiveContext) -> EngineResult:
        """
        Ask the user a targeted clarification question.
        Uses LLM to generate the question from context.
        """
        clarify_system = (
            "The user's request is ambiguous. Ask exactly ONE short, focused question "
            "to clarify the most important missing detail. Do not list options. "
            "Do not explain why you're asking."
        )
        system, messages = self._prompt.build_completion(ctx, extra_system=clarify_system)

        llm_response = await self._llm.complete(
            messages,
            system=system,
            tier=ModelTier.FAST,
            max_tokens=128,
        )

        return EngineResult(
            response=llm_response.content,
            routing_decision=RoutingDecision.CLARIFY,
            session_id=ctx.session_id,
        )

    # ── Private: Deliberate Path ──────────────────────────────────────

    async def _deliberate_path(self, ctx: CognitiveContext) -> EngineResult:
        """
        System 2 path: full planning cycle.
        1. Create goal
        2. Generate plan (LLM-based if use_llm_for_planning, else template)
        3. Execute plan steps
        4. Synthesize final response via LLM
        """
        # Goal
        goal = self._planner.create_goal(ctx)
        log.info("engine.goal_created", goal_id=goal.id, title=goal.title[:60])

        # Plan generation
        if (
            self._use_llm_planning
            and ctx.intent
            and ctx.intent.category
            in (
                IntentCategory.TASK_REQUEST,
                IntentCategory.COMMAND,
                IntentCategory.UNKNOWN,
            )
        ):
            plan = await self._llm_generate_plan(ctx)
        else:
            plan = self._planner.create_plan(ctx)

        log.info("engine.plan_created", plan_id=plan.id, steps=len(plan.steps))

        # Execute
        step_results = await self._executor.execute_plan(
            plan,
            ctx,
            stop_on_approval_required=True,
        )

        return self._synthesize_result(ctx, step_results)

    # ── Private: LLM Intent Classification ───────────────────────────

    async def _llm_classify_intent(self, ctx: CognitiveContext) -> CognitiveContext:
        """
        Use LLM to classify UNKNOWN intents.
        Updates ctx.intent in place.
        """
        system, messages = self._prompt.build_intent_classification_prompt(ctx.user_message)
        response = await self._llm.complete(
            messages,
            system=system,
            tier=ModelTier.FAST,
            max_tokens=128,
            temperature=0.0,
        )

        try:
            data = json.loads(response.content.strip())
            from buddy.cognitive.types import Intent, IntentCategory, RiskLevel

            ctx.intent = Intent(
                category=IntentCategory(data.get("category", "unknown")),
                confidence=float(data.get("confidence", 0.5)),
                raw_text=ctx.user_message,
                is_multi_step=bool(data.get("is_multi_step", False)),
                mentions_external_system=bool(data.get("mentions_external_system", False)),
                inferred_risk=RiskLevel(data.get("inferred_risk", "low")),
            )

            # Re-route with enriched intent
            from buddy.cognitive.router import CognitiveRouter

            # Only update routing decision if we have clearer intent now
            if ctx.intent.category != IntentCategory.UNKNOWN:
                router = CognitiveRouter()
                ctx = router.route(ctx.user_message, context=ctx)

        except (json.JSONDecodeError, KeyError, ValueError) as exc:
            log.warning("engine.llm_classify_failed", error=str(exc))
            # Keep original UNKNOWN intent, route to DELIBERATE_PATH
            ctx.routing_decision = RoutingDecision.DELIBERATE_PATH

        return ctx

    # ── Private: LLM Plan Generation ─────────────────────────────────

    async def _llm_generate_plan(self, ctx: CognitiveContext) -> Plan:
        """
        Use LLM to generate a structured plan for the current goal.
        Falls back to template-based planning on parse failure.
        """
        system, messages = self._prompt.build_planning_prompt(ctx)
        response = await self._llm.complete(
            messages,
            system=system,
            tier=ModelTier.STANDARD,
            max_tokens=1024,
            temperature=0.2,  # Low temperature for structured output
        )

        try:
            steps_data = json.loads(response.content.strip())
            if not isinstance(steps_data, list):
                raise ValueError("Expected JSON array of steps")

            steps = []
            for s in steps_data:
                steps.append(
                    PlanStep(
                        description=s.get("description", "Unnamed step"),
                        tool=s.get("tool"),
                        risk=RiskLevel(s.get("risk", "low")),
                        requires_approval=bool(s.get("requires_approval", False)),
                    )
                )

            from buddy.cognitive.types import Plan

            goal = ctx.active_goal
            if not goal:
                goal = self._planner.create_goal(ctx)

            plan = Plan(
                goal_id=goal.id,
                steps=steps,
                confidence=0.90,  # LLM-generated plans have higher confidence
            )

            # Register in planner registry
            self._planner._plans[plan.id] = plan
            self._planner._goal_plans[goal.id] = plan.id
            ctx.active_plan = plan

            log.info(
                "engine.llm_plan_generated",
                plan_id=plan.id,
                steps=len(steps),
                model=response.model,
            )
            return plan

        except (json.JSONDecodeError, ValueError, KeyError) as exc:
            log.warning("engine.llm_plan_parse_failed", error=str(exc))
            # Fallback to template-based plan
            return self._planner.create_plan(ctx)

    # ── Private: Result Synthesis ─────────────────────────────────────

    def _synthesize_result(
        self,
        ctx: CognitiveContext,
        step_results: list[dict],
    ) -> EngineResult:
        """
        Build final EngineResult from step execution results.
        If awaiting approval, surface that. Otherwise build response.
        """
        plan = ctx.active_plan
        goal = ctx.active_goal

        # Check approval gate
        awaiting = any(r.get("status") == "awaiting_approval" for r in step_results)
        if awaiting:
            approval_step = next(
                (r for r in step_results if r.get("status") == "awaiting_approval"),
                None,
            )
            step_desc = approval_step.get("description", "") if approval_step else ""
            risk = approval_step.get("risk", "high") if approval_step else "high"

            return EngineResult(
                response=(
                    f"I need your approval before proceeding.\n\n"
                    f"Next step: **{step_desc}**\n"
                    f"Risk level: `{risk}`\n\n"
                    f"Reply 'yes' or 'approve' to continue, or 'cancel' to abort."
                ),
                routing_decision=RoutingDecision.DELIBERATE_PATH,
                session_id=ctx.session_id,
                goal_id=goal.id if goal else None,
                plan_id=plan.id if plan else None,
                plan_progress=round(plan.progress, 2) if plan else 0.0,
                awaiting_approval=True,
                pending_step=step_desc,
            )

        # Check failure
        failed = any(r.get("status") == "failed" for r in step_results)
        if failed:
            failed_step = next((r for r in step_results if r.get("status") == "failed"), {})
            return EngineResult(
                response=(
                    f"I encountered an error: {failed_step.get('error', 'Unknown error')}.\n"
                    f"Step: {failed_step.get('description', '')}"
                ),
                routing_decision=RoutingDecision.DELIBERATE_PATH,
                session_id=ctx.session_id,
                goal_id=goal.id if goal else None,
                plan_id=plan.id if plan else None,
                error=failed_step.get("error"),
            )

        # Build completion summary
        completed_steps = [r for r in step_results if r.get("status") == "completed"]
        summary_parts = [f"✓ {s.get('description', '')}" for s in completed_steps]

        response = "\n".join(summary_parts) if summary_parts else "Done."
        if plan and plan.is_complete and goal:
            self._memory.record_turn("assistant", response)

        return EngineResult(
            response=response,
            routing_decision=RoutingDecision.DELIBERATE_PATH,
            session_id=ctx.session_id,
            goal_id=goal.id if goal else None,
            plan_id=plan.id if plan else None,
            plan_progress=round(plan.progress, 2) if plan else 1.0,
        )
