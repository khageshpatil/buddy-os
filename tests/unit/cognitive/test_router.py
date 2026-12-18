"""Tests for buddy.cognitive.router — Cognitive Router (Triage)."""

from __future__ import annotations

import pytest

from buddy.cognitive.router import CognitiveRouter
from buddy.cognitive.types import (
    CognitiveContext,
    IntentCategory,
    RiskLevel,
    RoutingDecision,
)


@pytest.fixture
def router() -> CognitiveRouter:
    return CognitiveRouter()


class TestGreetingRouting:
    def test_hello(self, router):
        ctx = router.route("Hello!")
        assert ctx.routing_decision == RoutingDecision.FAST_PATH
        assert ctx.intent.category == IntentCategory.GREETING

    def test_good_morning(self, router):
        ctx = router.route("Good morning, Buddy")
        assert ctx.routing_decision == RoutingDecision.FAST_PATH
        assert ctx.intent.category == IntentCategory.GREETING

    def test_hey(self, router):
        ctx = router.route("hey")
        assert ctx.routing_decision == RoutingDecision.FAST_PATH


class TestAcknowledgmentRouting:
    def test_ok(self, router):
        ctx = router.route("ok")
        assert ctx.routing_decision == RoutingDecision.FAST_PATH
        assert ctx.intent.category == IntentCategory.ACKNOWLEDGMENT

    def test_thanks(self, router):
        ctx = router.route("thanks!")
        assert ctx.routing_decision == RoutingDecision.FAST_PATH

    def test_sounds_good(self, router):
        ctx = router.route("Sounds good, will do")
        assert ctx.routing_decision == RoutingDecision.FAST_PATH


class TestFactualQuestionRouting:
    def test_what_is(self, router):
        ctx = router.route("What is Python?")
        assert ctx.routing_decision == RoutingDecision.FAST_PATH
        assert ctx.intent.category == IntentCategory.FACTUAL_QUESTION

    def test_how_many(self, router):
        ctx = router.route("How many tests are there?")
        assert ctx.routing_decision == RoutingDecision.FAST_PATH

    def test_who_is(self, router):
        ctx = router.route("Who is the creator of Python?")
        assert ctx.routing_decision == RoutingDecision.FAST_PATH


class TestFollowUpRouting:
    def test_tell_me_more(self, router):
        ctx = router.route("Tell me more about that")
        assert ctx.routing_decision == RoutingDecision.FAST_PATH
        assert ctx.intent.category == IntentCategory.FOLLOW_UP

    def test_continue(self, router):
        ctx = router.route("Continue")
        assert ctx.routing_decision == RoutingDecision.FAST_PATH


class TestComplexTaskRouting:
    def test_multi_step_goes_deliberate(self, router):
        ctx = router.route(
            "First, read the config file, then update the database connection string, "
            "and finally restart the server"
        )
        assert ctx.routing_decision == RoutingDecision.DELIBERATE_PATH
        assert ctx.complexity.is_multi_step

    def test_conditional_goes_deliberate(self, router):
        ctx = router.route("If the tests pass then deploy to staging otherwise rollback")
        assert ctx.routing_decision == RoutingDecision.DELIBERATE_PATH
        assert ctx.complexity.is_conditional

    def test_external_system_goes_deliberate(self, router):
        ctx = router.route("Push my changes to GitHub and open a pull request")
        assert ctx.routing_decision == RoutingDecision.DELIBERATE_PATH
        assert ctx.complexity.mentions_external


class TestRiskAssessment:
    def test_destructive_is_high_risk(self, router):
        ctx = router.route("Delete all old log files")
        assert ctx.intent.inferred_risk == RiskLevel.HIGH
        assert ctx.routing_decision == RoutingDecision.DELIBERATE_PATH

    def test_send_email_is_high_risk(self, router):
        ctx = router.route("Send an email to my team about the deployment")
        assert ctx.intent.inferred_risk == RiskLevel.HIGH
        assert ctx.routing_decision == RoutingDecision.DELIBERATE_PATH

    def test_financial_is_critical(self, router):
        ctx = router.route("Process this payment for the subscription")
        assert ctx.intent.inferred_risk == RiskLevel.CRITICAL

    def test_simple_question_is_low_risk(self, router):
        ctx = router.route("What is the capital of France?")
        assert ctx.intent.inferred_risk == RiskLevel.LOW


class TestAmbiguityAndClarify:
    def test_vague_it_references_raise_ambiguity(self, router):
        ctx = router.route("Update it so that it works with them and those")
        assert ctx.complexity.ambiguity > 0

    def test_context_preserved(self, router):
        existing_ctx = CognitiveContext(session_id="sess_1")
        ctx = router.route("Hello", context=existing_ctx)
        assert ctx.session_id == "sess_1"
        assert ctx.routing_decision == RoutingDecision.FAST_PATH


class TestComplexitySignals:
    def test_complexity_score_range(self, router):
        for text in ["hi", "What is 2+2?", "Deploy to AWS and notify the team on Slack"]:
            ctx = router.route(text)
            assert 0.0 <= ctx.complexity.score <= 1.0

    def test_empty_string(self, router):
        ctx = router.route("")
        assert ctx.complexity.score == 0.0

    def test_confidence_range(self, router):
        ctx = router.route("Hello")
        assert 0.0 <= ctx.intent.confidence <= 1.0
