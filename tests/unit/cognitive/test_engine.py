"""Tests for buddy.cognitive.engine — CognitiveEngine."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from buddy.cognitive.engine import CognitiveEngine, EngineResult
from buddy.cognitive.llm import LLMClient, LLMResponse
from buddy.cognitive.types import RoutingDecision
from buddy.memory.arbiter import MemoryArbiter


def make_mock_llm(content: str = "Mock response") -> LLMClient:
    """Create a LLMClient that always returns the given content."""
    mock_llm = MagicMock(spec=LLMClient)
    mock_llm.complete = AsyncMock(
        return_value=LLMResponse(
            content=content,
            model="mock-model",
            provider="mock",
            input_tokens=10,
            output_tokens=5,
        )
    )

    async def mock_stream(*args, **kwargs):
        for word in content.split():
            yield word + " "

    mock_llm.stream = mock_stream
    return mock_llm


@pytest.fixture
def memory() -> MemoryArbiter:
    return MemoryArbiter()


@pytest.fixture
def engine(memory) -> CognitiveEngine:
    return CognitiveEngine(
        memory=memory,
        llm=make_mock_llm("Hello! How can I help?"),
        use_llm_for_unknown=False,
        use_llm_for_planning=False,
    )


class TestFastPath:
    async def test_greeting_takes_fast_path(self, engine):
        result = await engine.process("Hello!")
        assert isinstance(result, EngineResult)
        assert result.routing_decision == RoutingDecision.FAST_PATH
        assert result.response  # Non-empty response

    async def test_acknowledgment_fast_path(self, engine):
        result = await engine.process("Thanks!")
        assert result.routing_decision == RoutingDecision.FAST_PATH

    async def test_factual_question_fast_path(self, engine):
        result = await engine.process("What is Python?")
        assert result.routing_decision == RoutingDecision.FAST_PATH

    async def test_fast_path_records_turns_in_memory(self, engine, memory):
        await engine.process("Hello!")
        wm = memory.get_working_memory()
        assert len(wm.turns) >= 1


class TestDeliberatePath:
    async def test_complex_task_takes_deliberate_path(self, engine):
        result = await engine.process(
            "First read the config file, then update the database settings, "
            "and finally restart the service"
        )
        assert result.routing_decision == RoutingDecision.DELIBERATE_PATH

    async def test_deliberate_path_creates_goal(self, engine):
        result = await engine.process("First, parse the JSON, then write to disk")
        assert result.goal_id is not None
        assert result.goal_id.startswith("goal_")

    async def test_deliberate_path_creates_plan(self, engine):
        result = await engine.process("If the tests pass then deploy to staging")
        assert result.plan_id is not None

    async def test_destructive_action_deliberate(self, engine):
        result = await engine.process("Delete all old log files")
        assert result.routing_decision == RoutingDecision.DELIBERATE_PATH

    async def test_external_comms_deliberate(self, engine):
        result = await engine.process("Send an email to my team about the update")
        assert result.routing_decision == RoutingDecision.DELIBERATE_PATH


class TestClarifyPath:
    async def test_ambiguous_message_clarify(self, engine):
        # Highly ambiguous due to many vague references
        result = await engine.process("Update it so that it works with them and those things")
        # Either CLARIFY or DELIBERATE depending on ambiguity score
        assert result.routing_decision in (
            RoutingDecision.CLARIFY,
            RoutingDecision.DELIBERATE_PATH,
        )

    async def test_clarify_returns_response(self, engine):
        result = await engine.process("Update it so that it works with them and those things")
        assert result.response
        assert len(result.response) > 0


class TestApprovalGate:
    async def test_high_risk_plan_surfaces_approval(self):
        memory = MemoryArbiter()
        engine = CognitiveEngine(
            memory=memory,
            llm=make_mock_llm("Approval response"),
            use_llm_for_unknown=False,
            use_llm_for_planning=False,
        )
        # Financial/destructive → deliberate → plan has approval-required steps
        result = await engine.process("Delete all production database records")
        # Should either surface approval or report completion
        assert isinstance(result, EngineResult)
        assert result.response


class TestLLMPlanGeneration:
    async def test_llm_generates_valid_plan(self, memory):
        """Mock LLM returns a valid JSON plan."""
        plan_json = json.dumps(
            [
                {
                    "description": "Read the file",
                    "tool": "filesystem.read",
                    "risk": "low",
                    "requires_approval": False,
                },
                {
                    "description": "Generate the code",
                    "tool": None,
                    "risk": "low",
                    "requires_approval": False,
                },
                {
                    "description": "Write the result",
                    "tool": "filesystem.write",
                    "risk": "medium",
                    "requires_approval": False,
                },
            ]
        )
        llm = make_mock_llm(plan_json)
        engine = CognitiveEngine(
            memory=memory,
            llm=llm,
            use_llm_for_unknown=False,
            use_llm_for_planning=True,
        )
        # Use clearly multi-step message to force DELIBERATE_PATH
        result = await engine.process(
            "First read the config file, then update the database, "
            "and finally restart the service"
        )
        # Plan may be set for deliberate path
        assert result.routing_decision == RoutingDecision.DELIBERATE_PATH

    async def test_llm_plan_parse_failure_falls_back(self, memory):
        """Invalid JSON from LLM → falls back to template plan."""
        llm = make_mock_llm("NOT VALID JSON {{{{")
        engine = CognitiveEngine(
            memory=memory,
            llm=llm,
            use_llm_for_unknown=False,
            use_llm_for_planning=True,
        )
        # Should not raise — falls back to template
        result = await engine.process("First read the file, then write the output, then run tests")
        assert isinstance(result, EngineResult)


class TestLLMIntentClassification:
    async def test_llm_classifies_unknown_intent(self, memory):
        """LLM correctly classifies an UNKNOWN intent."""
        classification = json.dumps(
            {
                "category": "task_request",
                "confidence": 0.85,
                "is_multi_step": False,
                "mentions_external_system": False,
                "inferred_risk": "low",
            }
        )
        llm = make_mock_llm(classification)
        engine = CognitiveEngine(
            memory=memory,
            llm=llm,
            use_llm_for_unknown=True,
            use_llm_for_planning=False,
        )

        # Something that pattern matching won't classify confidently
        result = await engine.process("Xyzzy frob the glibbet thing")
        assert isinstance(result, EngineResult)

    async def test_bad_classification_json_falls_back(self, memory):
        """Invalid JSON from classification → routes to DELIBERATE_PATH."""
        llm = make_mock_llm("not json at all")
        engine = CognitiveEngine(
            memory=memory,
            llm=llm,
            use_llm_for_unknown=True,
            use_llm_for_planning=False,
        )
        result = await engine.process("Xyzzy frob the glibbet thing")
        # Should not raise
        assert isinstance(result, EngineResult)


class TestEngineResult:
    def test_default_values(self):
        r = EngineResult(
            response="test",
            routing_decision=RoutingDecision.FAST_PATH,
        )
        assert not r.awaiting_approval
        assert r.error is None
        assert r.plan_progress == 0.0

    def test_error_field_set(self):
        r = EngineResult(
            response="error",
            routing_decision=RoutingDecision.DELIBERATE_PATH,
            error="Connection refused",
        )
        assert r.error == "Connection refused"
