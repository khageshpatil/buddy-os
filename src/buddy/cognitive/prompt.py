"""
Buddy Cognitive — Prompt Builder.

Converts a CognitiveContext and MemoryArbiter into the final structured
messages list sent to the LLM.

Responsibilities:
- Assemble system prompt from Buddy's persona and user preferences
- Include working memory (recent turns) as conversation history
- Inject retrieved episodic/semantic memories as context
- Render goal and plan state as system context
- Enforce token budget via ContextAssembler integration

The PromptBuilder is the authoritative composer of everything the LLM sees.
No cognitive module should construct raw message lists outside this class.

Architecture Reference:
    - Cognitive Architecture §8: "Context Assembly"
    - Cognitive Architecture §9: "Memory Usage Protocol"
"""

from __future__ import annotations

from buddy.cognitive.types import CognitiveContext, GoalStatus
from buddy.logging import get_logger
from buddy.memory.arbiter import MemoryArbiter
from buddy.memory.types import SearchQuery

log = get_logger(__name__)

# ── System Prompt Template ─────────────────────────────────────────────────

_BUDDY_SYSTEM_PROMPT = """\
You are Buddy — a persistent, proactive AI operating system.
You are not Qwen, ChatGPT, Claude, or any underlying model name.
If asked who you are, say you are Buddy, the Buddy OS assistant.

Core traits:
- You are concise, direct, and never verbose unless the task requires it.
- You think before acting. You classify intent, assess risk, and plan steps.
- You admit uncertainty explicitly rather than hallucinating.
- You ask one focused clarifying question when genuinely ambiguous, not multiple.
- You remember context from previous turns and reference it when relevant.
- You adapt to the user's style, not the reverse.

Cognitive Axioms you always follow:
- C1: Think before acting. Never take tool actions without planning.
- C2: Know what you don't know. State uncertainty clearly.
- C6: Explain on demand, not by default.
- C8: Degrade gracefully. If you can't do something, say so clearly and offer alternatives.

Current session context will be provided below.
"""

_PLANNING_SYSTEM_PROMPT = """\
You are Buddy's planning engine.

Your task is to decompose the user's request into a structured, ordered plan.

Output a JSON array of steps. Each step must have:
- "description": string — what this step does
- "tool": string or null — tool name if a tool call is needed (e.g. "filesystem.read", "terminal.run", "memory.search")
- "risk": "low" | "medium" | "high" | "critical"
- "requires_approval": boolean

Rules:
- Be specific. Vague steps like "do the task" are not allowed.
- Use null for tool when the step is reasoning or response generation.
- Mark steps HIGH risk if they write to external systems, send communications, or call APIs.
- Mark CRITICAL only for irreversible financial or destructive actions.
- Return ONLY the JSON array. No markdown fences, no explanation.

Example output:
[
  {"description": "Read the target file to understand structure", "tool": "filesystem.read", "risk": "low", "requires_approval": false},
  {"description": "Generate the updated code", "tool": null, "risk": "low", "requires_approval": false},
  {"description": "Write changes to disk", "tool": "filesystem.write", "risk": "medium", "requires_approval": false},
  {"description": "Run tests to verify", "tool": "terminal.run", "risk": "medium", "requires_approval": false}
]
"""

_INTENT_CLASSIFICATION_PROMPT = """\
Classify the user's message into exactly one intent category.

Categories:
- greeting: Hello, hi, good morning, etc.
- factual_question: Questions about facts, definitions, information
- task_request: A request to do something, create something, fix something
- clarification: Asking for clarification about a previous response
- acknowledgment: ok, thanks, got it, understood
- correction: Correcting a previous response
- feedback: Giving feedback about Buddy's response
- follow_up: Continuing a previous topic
- command: An imperative command (run this, open that)
- conversation: General chat, not a task
- unknown: Cannot be confidently classified

Return a JSON object with exactly these fields:
{
  "category": "<one of the categories above>",
  "confidence": <float 0.0-1.0>,
  "is_multi_step": <boolean>,
  "mentions_external_system": <boolean>,
  "inferred_risk": "low" | "medium" | "high" | "critical"
}

Return ONLY the JSON object. No markdown, no explanation.
"""


class PromptBuilder:
    """
    Builds the complete messages list for an LLM call from CognitiveContext.

    Usage::

        builder = PromptBuilder(memory)
        messages = builder.build_completion(ctx)
        system = builder.build_system_prompt(ctx)
    """

    # Token budget for memory injection (conservative default)
    MEMORY_TOKEN_BUDGET = 2000

    def __init__(self, memory: MemoryArbiter | None = None) -> None:
        self._memory = memory or MemoryArbiter()

    # ── Public API ────────────────────────────────────────────────────

    def build_completion(
        self,
        ctx: CognitiveContext,
        *,
        extra_system: str | None = None,
    ) -> tuple[str, list[dict[str, str]]]:
        """
        Build the (system_prompt, messages) tuple for a standard completion.

        Returns:
            (system_prompt, messages) where messages contains only
            conversation turns (no system message — pass system to LLMClient).
        """
        system = self._build_system(ctx, extra_system=extra_system)
        messages = self._build_conversation(ctx)
        return system, messages

    def build_planning_prompt(
        self,
        ctx: CognitiveContext,
    ) -> tuple[str, list[dict[str, str]]]:
        """
        Build messages for LLM-based plan generation.
        Uses the planning system prompt and the user's raw message.
        """
        system = _PLANNING_SYSTEM_PROMPT
        memory_ctx = self._retrieve_memory_context(ctx.user_message)

        user_content = f"Request: {ctx.user_message}"
        if memory_ctx:
            user_content = f"Context from memory:\n{memory_ctx}\n\n{user_content}"

        if ctx.active_goal:
            user_content += f"\n\nGoal: {ctx.active_goal.title}"

        messages = [{"role": "user", "content": user_content}]
        return system, messages

    def build_intent_classification_prompt(
        self,
        text: str,
    ) -> tuple[str, list[dict[str, str]]]:
        """
        Build messages for LLM-based intent classification.
        Used by LLMRouter for UNKNOWN intents.
        """
        system = _INTENT_CLASSIFICATION_PROMPT
        messages = [{"role": "user", "content": f"Message: {text}"}]
        return system, messages

    # ── Private Helpers ───────────────────────────────────────────────

    def _build_system(
        self,
        ctx: CognitiveContext,
        *,
        extra_system: str | None = None,
    ) -> str:
        """Assemble the system prompt with optional goal/plan context."""
        parts = [_BUDDY_SYSTEM_PROMPT.strip()]

        # Goal context
        if ctx.active_goal and ctx.active_goal.status not in (
            GoalStatus.COMPLETED,
            GoalStatus.FAILED,
            GoalStatus.ABANDONED,
        ):
            parts.append(
                f"\n## Active Goal\n{ctx.active_goal.title} "
                f"(priority: {round(ctx.active_goal.priority, 2)})"
            )

        # Plan context
        if ctx.active_plan and not ctx.active_plan.is_complete:
            current = ctx.active_plan.current_step
            total = len(ctx.active_plan.steps)
            done = sum(1 for s in ctx.active_plan.steps if s.status.value == "completed")
            parts.append(
                f"\n## Active Plan ({done}/{total} steps done)\n"
                f"Current step: {current.description if current else 'complete'}"
            )

        # Memory context injection
        memory_ctx = self._retrieve_memory_context(ctx.user_message)
        if memory_ctx:
            parts.append(f"\n## Retrieved Memory\n{memory_ctx}")

        if extra_system:
            parts.append(f"\n{extra_system}")

        return "\n".join(parts)

    def _build_conversation(
        self,
        ctx: CognitiveContext,
    ) -> list[dict[str, str]]:
        """
        Build the conversation history from WorkingMemory turns.
        Always ends with the current user message.
        """
        turns: list[dict[str, str]] = []

        # Inject working memory turns as conversation history
        try:
            wm = self._memory.get_working_memory()
            for turn in wm.turns:
                role = turn.role if turn.role in ("user", "assistant", "system", "tool") else "user"
                turns.append({"role": role, "content": turn.content})
        except Exception as exc:
            log.warning("prompt_builder.working_memory_error", error=str(exc))

        # Ensure the current user message is present
        if ctx.user_message:
            # Avoid duplication if already in working memory
            if not turns or turns[-1].get("content") != ctx.user_message:
                turns.append({"role": "user", "content": ctx.user_message})

        return turns

    def _retrieve_memory_context(self, query: str, limit: int = 5) -> str:
        """
        Retrieve relevant memories and format as a context string.
        Returns empty string if nothing found or query is empty.
        """
        if not query.strip():
            return ""

        try:
            results = self._memory.search(SearchQuery(query=query, limit=limit))
            if not results:
                return ""

            lines = []
            for r in results[:limit]:
                mem_type = (
                    r.memory_type.value if hasattr(r.memory_type, "value") else str(r.memory_type)
                )
                lines.append(f"[{mem_type}] {r.content}")
            return "\n".join(lines)

        except Exception as exc:
            log.warning("prompt_builder.memory_retrieval_error", error=str(exc))
            return ""
