"""
Buddy Cognitive — Planner.

Handles the Deliberate Path (System 2) planning cycle:
1. Goal creation from user intent
2. Plan generation (step decomposition)
3. Plan validation and step ordering
4. Execution state tracking (step advancement, failure recording)

The Planner does NOT call LLMs or tools. It generates and tracks structured
plans from templated patterns and structured intent. LLM-based plan generation
is deferred to Milestone 4 (Cognitive Engine with LiteLLM integration).

Architecture Reference:
    - Cognitive Architecture §5: "Planning System"
    - Cognitive Architecture §5.2: "Plan Generation"
"""

from __future__ import annotations

from typing import Any

from buddy.cognitive.types import (
    CognitiveContext,
    Goal,
    GoalStatus,
    GoalTier,
    Intent,
    IntentCategory,
    Plan,
    PlanStep,
    RiskLevel,
    RoutingDecision,
    StepStatus,
)
from buddy.logging import get_logger

log = get_logger(__name__)


# ── Plan Templates ────────────────────────────────────────────────────────

# Structural plan templates for common task patterns.
# Each template is a list of (description, tool | None) tuples.
_PLAN_TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "factual_question": [
        {"description": "Retrieve relevant context from memory", "tool": "memory.search"},
        {"description": "Generate answer using available context", "tool": None},
        {"description": "Respond to user", "tool": None},
    ],
    "task_request_generic": [
        {"description": "Understand full intent and requirements", "tool": None},
        {"description": "Retrieve relevant memory and context", "tool": "memory.search"},
        {"description": "Formulate approach and present to user if risky", "tool": None},
        {"description": "Execute primary action", "tool": None},
        {"description": "Verify result and summarize", "tool": None},
    ],
    "task_request_code": [
        {"description": "Understand the code task and scope", "tool": None},
        {"description": "Read relevant files for context", "tool": "filesystem.read"},
        {"description": "Generate the code or transformation", "tool": None},
        {"description": "Write result to file", "tool": "filesystem.write"},
        {"description": "Run tests to verify", "tool": "terminal.run"},
        {"description": "Summarize changes made", "tool": None},
    ],
    "task_request_external": [
        {"description": "Parse the external action request", "tool": None},
        {"description": "Retrieve credentials and context", "tool": "memory.search"},
        {"description": "Confirm action with user before executing", "tool": None},
        {"description": "Execute external action", "tool": None},
        {"description": "Record outcome and notify user", "tool": None},
    ],
    "greeting": [
        {"description": "Respond with contextual greeting", "tool": None},
    ],
    "default": [
        {"description": "Understand the request", "tool": None},
        {"description": "Gather context", "tool": None},
        {"description": "Execute and respond", "tool": None},
    ],
}


def _pick_template(intent: Intent) -> str:
    """Select the best plan template based on intent and signals."""
    if intent.category == IntentCategory.GREETING:
        return "greeting"

    if intent.category == IntentCategory.FACTUAL_QUESTION:
        return "factual_question"

    if intent.category == IntentCategory.TASK_REQUEST:
        if intent.mentions_external_system:
            return "task_request_external"
        # Heuristic: if raw text mentions code/file keywords → code template
        code_keywords = {
            "code",
            "function",
            "file",
            "class",
            "test",
            "refactor",
            "write",
            "implement",
            "fix",
        }
        words = set(intent.raw_text.lower().split())
        if words & code_keywords:
            return "task_request_code"
        return "task_request_generic"

    return "default"


def _build_plan_steps(template_key: str, intent: Intent) -> list[PlanStep]:
    """Instantiate PlanStep objects from the chosen template."""
    template = _PLAN_TEMPLATES.get(template_key, _PLAN_TEMPLATES["default"])
    steps: list[PlanStep] = []

    for t in template:
        risk = RiskLevel.LOW
        if t.get("tool") in {"filesystem.write", "terminal.run"}:
            risk = RiskLevel.MEDIUM
        if (
            intent.mentions_external_system
            and t.get("tool") is None
            and "action" in t["description"].lower()
        ):
            risk = RiskLevel.HIGH

        requires_approval = (
            risk in (RiskLevel.HIGH, RiskLevel.CRITICAL)
            or intent.inferred_risk == RiskLevel.CRITICAL
        )

        steps.append(
            PlanStep(
                description=t["description"],
                tool=t.get("tool"),
                risk=risk,
                requires_approval=requires_approval,
            )
        )

    return steps


class Planner:
    """
    Deliberate Path planner — creates and tracks structured plans from user intents.

    Lifecycle:
        create_goal()  → create a Goal from CognitiveContext
        create_plan()  → decompose Goal into ordered PlanSteps
        advance_step() → mark current step complete, move to next
        fail_step()    → record step failure with error message
    """

    def __init__(self) -> None:
        self._goals: dict[str, Goal] = {}
        self._plans: dict[str, Plan] = {}  # keyed by plan_id
        self._goal_plans: dict[str, str] = {}  # goal_id → plan_id

    # ── Goal Management ───────────────────────────────────────────────

    def create_goal(self, ctx: CognitiveContext) -> Goal:
        """
        Create a reactive Goal from the current CognitiveContext.
        Attaches it to the context as active_goal.
        """
        intent = ctx.intent
        title = intent.raw_text[:80] if intent else ctx.user_message[:80]

        risk = intent.inferred_risk if intent else RiskLevel.LOW
        urgency = 0.8 if ctx.routing_decision == RoutingDecision.DELIBERATE_PATH else 0.5

        goal = Goal(
            title=title,
            tier=GoalTier.REACTIVE,
            status=GoalStatus.ACTIVE,
            urgency=urgency,
            risk=risk,
        )
        goal.compute_priority()
        self._goals[goal.id] = goal
        ctx.active_goal = goal

        log.info("planner.goal_created", goal_id=goal.id, title=title)
        return goal

    def get_goal(self, goal_id: str) -> Goal | None:
        return self._goals.get(goal_id)

    # ── Plan Management ───────────────────────────────────────────────

    def create_plan(self, ctx: CognitiveContext) -> Plan:
        """
        Generate a Plan for the active goal in CognitiveContext.
        Selects a template based on intent, instantiates steps.
        """
        if not ctx.active_goal:
            ctx.active_goal = self.create_goal(ctx)

        goal = ctx.active_goal
        intent = ctx.intent

        template_key = _pick_template(intent) if intent else "default"
        steps = (
            _build_plan_steps(template_key, intent)
            if intent
            else _build_plan_steps("default", intent)
        )  # type: ignore[arg-type]

        plan = Plan(
            goal_id=goal.id,
            steps=steps,
            confidence=0.85 if template_key != "default" else 0.60,
        )

        self._plans[plan.id] = plan
        self._goal_plans[goal.id] = plan.id
        goal.status = GoalStatus.IN_PROGRESS
        ctx.active_plan = plan

        log.info(
            "planner.plan_created",
            plan_id=plan.id,
            goal_id=goal.id,
            template=template_key,
            steps=len(steps),
        )
        return plan

    def get_plan(self, plan_id: str) -> Plan | None:
        return self._plans.get(plan_id)

    def get_plan_for_goal(self, goal_id: str) -> Plan | None:
        plan_id = self._goal_plans.get(goal_id)
        return self._plans.get(plan_id) if plan_id else None

    # ── Step Advancement ──────────────────────────────────────────────

    def advance_step(
        self,
        plan: Plan,
        result: Any = None,
        *,
        step: PlanStep | None = None,
    ) -> PlanStep | None:
        """
        Mark a step as COMPLETED and return the next pending step.

        Args:
            plan: The active Plan.
            result: Execution result to store on the step.
            step: Direct step reference (preferred). Falls back to plan.current_step.

        Returns:
            The next pending PlanStep, or None if the plan is done.
        """
        current = step if step is not None else plan.current_step
        if current is None:
            return None

        current.status = StepStatus.COMPLETED
        current.result = result

        log.debug(
            "planner.step_completed",
            step_id=current.id,
            description=current.description,
            progress=round(plan.progress, 2),
        )

        # Check completion
        if plan.is_complete:
            goal = self._goals.get(plan.goal_id)
            if goal:
                goal.status = GoalStatus.COMPLETED
            log.info("planner.plan_complete", plan_id=plan.id, goal_id=plan.goal_id)

        return plan.current_step

    def fail_step(self, plan: Plan, error: str) -> None:
        """Mark the current pending step as FAILED with an error message."""
        current = plan.current_step
        if current:
            current.status = StepStatus.FAILED
            current.error = error

            goal = self._goals.get(plan.goal_id)
            if goal:
                goal.status = GoalStatus.FAILED

            log.error(
                "planner.step_failed",
                step_id=current.id,
                description=current.description,
                error=error,
            )

    def skip_step(self, plan: Plan, reason: str = "") -> PlanStep | None:
        """Skip the current pending step (e.g., tool not available, pre-condition met)."""
        current = plan.current_step
        if current:
            current.status = StepStatus.SKIPPED
            current.error = reason or "Skipped"
            log.debug("planner.step_skipped", step_id=current.id, reason=reason)
        return plan.current_step
