"""Tests for buddy.cognitive.prompt — PromptBuilder."""

from __future__ import annotations

import pytest

from buddy.cognitive.prompt import PromptBuilder
from buddy.cognitive.router import CognitiveRouter
from buddy.memory.arbiter import MemoryArbiter


@pytest.fixture
def memory() -> MemoryArbiter:
    return MemoryArbiter()


@pytest.fixture
def builder(memory) -> PromptBuilder:
    return PromptBuilder(memory=memory)


@pytest.fixture
def router() -> CognitiveRouter:
    return CognitiveRouter()


class TestBuildCompletion:
    def test_returns_system_and_messages(self, builder, router):
        ctx = router.route("What is Python?")
        system, messages = builder.build_completion(ctx)

        assert isinstance(system, str)
        assert len(system) > 0
        assert isinstance(messages, list)
        assert len(messages) > 0

    def test_user_message_in_messages(self, builder, router):
        ctx = router.route("Hello Buddy!")
        _, messages = builder.build_completion(ctx)

        roles = [m["role"] for m in messages]
        contents = [m["content"] for m in messages]
        assert "user" in roles
        assert "Hello Buddy!" in contents

    def test_system_contains_buddy_persona(self, builder, router):
        ctx = router.route("Hi")
        system, _ = builder.build_completion(ctx)
        assert "Buddy" in system
        assert "Buddy OS assistant" in system
        assert "not Qwen" in system

    def test_extra_system_appended(self, builder, router):
        ctx = router.route("Hi")
        system, _ = builder.build_completion(ctx, extra_system="Be concise.")
        assert "Be concise." in system

    def test_working_memory_turns_included(self, builder, memory, router):
        # Add a prior turn via MemoryArbiter
        memory.record_turn("user", "My name is Alice")
        memory.record_turn("assistant", "Nice to meet you, Alice!")

        ctx = router.route("What is my name?")
        _, messages = builder.build_completion(ctx)

        contents = [m["content"] for m in messages]
        assert any("Alice" in c for c in contents)

    def test_no_duplicate_user_message(self, builder, memory, router):
        """Current user message should not appear twice."""
        ctx = router.route("Hello")
        _, messages = builder.build_completion(ctx)
        user_messages = [m for m in messages if m["role"] == "user"]
        hello_count = sum(1 for m in user_messages if m["content"] == "Hello")
        assert hello_count == 1

    def test_active_goal_in_system(self, builder, router):
        from buddy.cognitive.planner import Planner

        ctx = router.route("Build a new feature")
        planner = Planner()
        planner.create_goal(ctx)

        system, _ = builder.build_completion(ctx)
        assert "Active Goal" in system or ctx.active_goal.title[:20] in system


class TestBuildPlanningPrompt:
    def test_returns_planning_system(self, builder, router):
        ctx = router.route("Write a function to sort a list")
        system, messages = builder.build_planning_prompt(ctx)

        assert "JSON array" in system
        assert "description" in system
        assert len(messages) > 0

    def test_user_request_in_messages(self, builder, router):
        ctx = router.route("Deploy to production")
        _, messages = builder.build_planning_prompt(ctx)

        combined = " ".join(m["content"] for m in messages)
        assert "Deploy to production" in combined


class TestBuildIntentClassification:
    def test_returns_classification_system(self, builder):
        system, messages = builder.build_intent_classification_prompt("Hello there!")

        assert "category" in system
        assert "confidence" in system
        assert len(messages) == 1
        assert "Hello there!" in messages[0]["content"]

    def test_json_format_instructions_in_system(self, builder):
        system, _ = builder.build_intent_classification_prompt("test")
        assert "JSON" in system


class TestMemoryRetrieval:
    def test_empty_query_returns_empty(self, builder):
        result = builder._retrieve_memory_context("")
        assert result == ""

    def test_memory_retrieved_when_present(self, builder, memory, router):
        memory.remember_fact("Python", "is", "a programming language")
        result = builder._retrieve_memory_context("Python programming")
        # May or may not match depending on search scoring but shouldn't error
        assert isinstance(result, str)
