"""
Buddy Cognitive — Reasoning and decision-making engine.

Implements the dual-process architecture (Cognitive Architecture §2):

System 1 — Fast Path (CognitiveRouter):
    Pattern-matched triage of every stimulus. LLM-free. <50ms.
    Outputs: FAST_PATH, DELIBERATE_PATH, CLARIFY, DEFER, IGNORE.

System 2 — Deliberate Path (Planner + Executor):
    Full planning cycle for novel/complex/risky requests.
    Planner decomposes goals into ordered PlanSteps.
    Executor dispatches steps to memory, tools, and LLMs.

LLM Integration (LLMClient + PromptBuilder):
    Provider fallback chain: Ollama → OpenAI → Anthropic.
    FAST / STANDARD / CAPABLE model tier selection by task type.
    Prompt assembly from CognitiveContext + MemoryArbiter.

Top-level API (CognitiveEngine):
    Single entry point. Wires all subsystems into one process() call.

Public API::

    from buddy.cognitive.engine import CognitiveEngine, EngineResult
    from buddy.cognitive.llm import LLMClient, ModelTier
    from buddy.cognitive.prompt import PromptBuilder
    from buddy.cognitive.router import CognitiveRouter
    from buddy.cognitive.planner import Planner
    from buddy.cognitive.executor import Executor
    from buddy.cognitive.types import (
        RoutingDecision, IntentCategory, RiskLevel,
        Goal, GoalStatus, Plan, PlanStep, CognitiveContext,
    )

References:
    - docs/architecture/cognitive-architecture.md §2: "The Cognitive Loop"
    - docs/architecture/cognitive-architecture.md §4: "Goal System"
    - docs/architecture/cognitive-architecture.md §5: "Planning System"
    - docs/architecture/design-document.md §16: "Technology Decision Matrix"
"""
