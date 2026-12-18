"""
Buddy Cognitive — Cognitive Router (Triage).

The Cognitive Router is the FIRST cognitive act for every stimulus.
It answers ONE question in under 50ms: How much thinking does this require?

Routing decisions (Cognitive Architecture §2.3):
  FAST_PATH       — Simple, pattern-matched; handle without full planning
  DELIBERATE_PATH — Complex / novel / risky; full planning cycle required
  CLARIFY         — Ambiguous; needs clarification question to user
  DEFER           — Low-priority; queue for later
  IGNORE          — Noise/irrelevant

Algorithm:
  1. Pattern-match against fast-path triggers (greetings, ack, factual)
  2. Detect complexity signals (multi-step, conditional, external systems)
  3. Detect risk signals (destructive, external comms, financial)
  4. Score ambiguity
  5. Return routing decision + intent + complexity snapshot

Architecture Reference:
    - Cognitive Architecture §2.3: "The Cognitive Router (Triage)"
    - Cognitive Architecture §2.4: "Fast Path (System 1)"
    - Cognitive Architecture §2.5: "Deliberate Path (System 2)"
"""

from __future__ import annotations

import re

from buddy.cognitive.types import (
    CognitiveContext,
    ComplexitySignals,
    Intent,
    IntentCategory,
    RiskLevel,
    RoutingDecision,
)
from buddy.logging import get_logger

log = get_logger(__name__)


# ── Pattern Libraries ─────────────────────────────────────────────────────

_GREETING_PATTERNS = re.compile(
    r"^\s*(hi|hello|hey|good\s+(morning|afternoon|evening)|what'?s\s+up|howdy|greetings)",
    re.IGNORECASE,
)

_ACKNOWLEDGMENT_PATTERNS = re.compile(
    r"^\s*(ok|okay|sure|thanks|thank\s+you|got\s+it|understood|noted|perfect|great|cool|awesome|sounds\s+good|will\s+do|roger)",
    re.IGNORECASE,
)

_FACTUAL_QUESTION_PATTERNS = re.compile(
    r"^\s*(what\s+(is|are|was|were)|who\s+(is|are|was|were)|when\s+(is|are|was|were|did)|where\s+(is|are|was|were)|how\s+many|how\s+much|define\s+|what'?s\s+the\s+(time|date|day))",
    re.IGNORECASE,
)

_FOLLOW_UP_PATTERNS = re.compile(
    r"^\s*(and\s+(also|then|what\s+about)|tell\s+me\s+more|continue|go\s+on|elaborate|expand\s+on|what\s+else|anything\s+else)",
    re.IGNORECASE,
)

# Complexity signal patterns
_MULTI_STEP_KEYWORDS = re.compile(
    r"\b(first|then|after\s+that|next|finally|step\s+\d|and\s+then|followed\s+by|once\s+(you|that|it)|when\s+(done|finished|complete))\b",
    re.IGNORECASE,
)

_CONDITIONAL_KEYWORDS = re.compile(
    r"\b(if\s+.{1,50}\s+then|otherwise|else|unless|in\s+case|depending\s+on|when\s+.{1,30}\s+(happen|occur|fail))\b",
    re.IGNORECASE,
)

_EXTERNAL_SYSTEM_KEYWORDS = re.compile(
    r"\b(github|gitlab|email|gmail|slack|notion|calendar|google|stripe|aws|deploy|ci|cd|api|webhook|database|postgres|redis|server|docker|kubernetes|k8s)\b",
    re.IGNORECASE,
)

_DESTRUCTIVE_KEYWORDS = re.compile(
    r"\b(delete|remove|drop|destroy|uninstall|wipe|clear\s+all|reset|overwrite|truncate|kill|terminate|purge)\b",
    re.IGNORECASE,
)

_FINANCIAL_KEYWORDS = re.compile(
    r"\b(pay|payment|charge|invoice|purchase|buy|subscribe|billing|credit\s+card|bank|transfer|refund|stripe|paypal)\b",
    re.IGNORECASE,
)

_COMMUNICATION_KEYWORDS = re.compile(
    r"\b(send\s+(email|message|sms|dm|slack|tweet|post)|reply\s+to|notify|contact|reach\s+out|schedule\s+(meeting|call|appointment))\b",
    re.IGNORECASE,
)


def _count_tokens(text: str) -> int:
    """Rough word-based token estimate."""
    return len(text.split())


class CognitiveRouter:
    """
    The Cognitive Router — fast triage of every incoming stimulus.

    Stateless and LLM-free. Uses regex pattern matching and heuristics
    to classify requests and select a processing path, all within <50ms.
    """

    # Complexity thresholds (Cognitive Architecture §2.3)
    FAST_PATH_THRESHOLD = 0.3
    DELIBERATE_PATH_THRESHOLD = 0.7
    AMBIGUITY_THRESHOLD = 0.5

    def route(
        self,
        text: str,
        context: CognitiveContext | None = None,
    ) -> CognitiveContext:
        """
        Classify an incoming message and return a populated CognitiveContext.

        Args:
            text: The raw user message or system event description.
            context: Existing CognitiveContext to update (creates new if None).

        Returns:
            Updated CognitiveContext with routing_decision, intent, and complexity.
        """
        ctx = context or CognitiveContext(user_message=text)
        ctx.user_message = text

        text_stripped = text.strip()

        # ── Step 1: Fast-path pattern matching ────────────────────────
        intent_category, confidence = self._classify_intent(text_stripped)

        # ── Step 2: Complexity analysis ───────────────────────────────
        complexity = self._assess_complexity(text_stripped)

        # ── Step 3: Routing decision ──────────────────────────────────
        decision = self._decide_route(
            text=text_stripped,
            intent_category=intent_category,
            confidence=confidence,
            complexity=complexity,
        )

        # ── Step 4: Risk assessment ───────────────────────────────────
        risk = self._assess_risk(text_stripped, complexity)

        ctx.intent = Intent(
            category=intent_category,
            confidence=confidence,
            raw_text=text_stripped,
            is_multi_step=complexity.is_multi_step,
            mentions_external_system=complexity.mentions_external,
            inferred_risk=risk,
        )
        ctx.complexity = complexity
        ctx.routing_decision = decision

        log.info(
            "cognitive_router.routed",
            decision=decision.value,
            intent=intent_category.value,
            confidence=round(confidence, 2),
            complexity_score=round(complexity.score, 2),
            risk=risk.value,
        )

        return ctx

    # ── Private Helpers ───────────────────────────────────────────────

    def _classify_intent(self, text: str) -> tuple[IntentCategory, float]:
        """Pattern-match to known intent categories. Returns (category, confidence)."""
        if _GREETING_PATTERNS.match(text):
            return IntentCategory.GREETING, 0.95

        if _ACKNOWLEDGMENT_PATTERNS.match(text):
            return IntentCategory.ACKNOWLEDGMENT, 0.90

        if _FOLLOW_UP_PATTERNS.match(text):
            return IntentCategory.FOLLOW_UP, 0.85

        if _FACTUAL_QUESTION_PATTERNS.match(text):
            return IntentCategory.FACTUAL_QUESTION, 0.80

        # Heuristic: question mark at end → question
        if text.endswith("?"):
            return IntentCategory.FACTUAL_QUESTION, 0.60

        # Heuristic: imperative verb start → command/task
        first_word = text.split()[0].lower() if text.split() else ""
        task_verbs = {
            "create",
            "make",
            "build",
            "write",
            "generate",
            "add",
            "update",
            "fix",
            "change",
            "refactor",
            "deploy",
            "run",
            "install",
            "set",
            "find",
            "search",
            "fetch",
            "get",
            "show",
            "list",
            "open",
            "send",
            "delete",
            "remove",
            "move",
            "copy",
            "rename",
            "help",
        }
        if first_word in task_verbs:
            return IntentCategory.TASK_REQUEST, 0.75

        return IntentCategory.UNKNOWN, 0.40

    def _assess_complexity(self, text: str) -> ComplexitySignals:
        """Extract structural complexity signals from raw text."""
        signals = ComplexitySignals()
        signals.token_count = _count_tokens(text)

        is_multi_step = bool(_MULTI_STEP_KEYWORDS.search(text))
        is_conditional = bool(_CONDITIONAL_KEYWORDS.search(text))
        mentions_external = bool(_EXTERNAL_SYSTEM_KEYWORDS.search(text))
        is_destructive = bool(_DESTRUCTIVE_KEYWORDS.search(text))

        signals.is_multi_step = is_multi_step
        signals.is_conditional = is_conditional
        signals.mentions_external = mentions_external
        signals.is_destructive = is_destructive

        # Score: weighted sum of signals
        raw_score = (
            (0.30 if is_multi_step else 0.0)
            + (0.20 if is_conditional else 0.0)
            + (0.25 if mentions_external else 0.0)
            + (0.35 if is_destructive else 0.0)
            + min(0.15, signals.token_count / 200)  # Length bonus, capped
        )
        signals.score = min(1.0, raw_score)

        # Ambiguity: unresolved pronouns or vague references
        vague_refs = len(
            re.findall(r"\b(it|this|that|they|them|those|these|the\s+thing)\b", text, re.IGNORECASE)
        )
        signals.ambiguity = min(1.0, vague_refs * 0.15)

        return signals

    def _assess_risk(self, text: str, complexity: ComplexitySignals) -> RiskLevel:
        """Determine inferred risk level of the request."""
        if bool(_FINANCIAL_KEYWORDS.search(text)):
            return RiskLevel.CRITICAL

        if complexity.is_destructive:
            return RiskLevel.HIGH

        if bool(_COMMUNICATION_KEYWORDS.search(text)) or complexity.mentions_external:
            return RiskLevel.HIGH

        if complexity.is_multi_step or complexity.is_conditional:
            return RiskLevel.MEDIUM

        return RiskLevel.LOW

    def _decide_route(
        self,
        text: str,
        intent_category: IntentCategory,
        confidence: float,
        complexity: ComplexitySignals,
    ) -> RoutingDecision:
        """Apply the routing algorithm from Cognitive Architecture §2.3."""

        # Fast-path patterns → immediate FAST_PATH
        if intent_category in (
            IntentCategory.GREETING,
            IntentCategory.ACKNOWLEDGMENT,
            IntentCategory.FOLLOW_UP,
        ):
            return RoutingDecision.FAST_PATH

        # ── Risk/safety guards run BEFORE any complexity threshold ────
        # Destructive actions always require deliberation
        if complexity.is_destructive or bool(_FINANCIAL_KEYWORDS.search(text)):
            return RoutingDecision.DELIBERATE_PATH

        # External communications always require deliberation
        if bool(_COMMUNICATION_KEYWORDS.search(text)):
            return RoutingDecision.DELIBERATE_PATH

        # External systems always require deliberation
        if complexity.mentions_external:
            return RoutingDecision.DELIBERATE_PATH
        # ─────────────────────────────────────────────────────────────

        # High-confidence simple factual → FAST_PATH
        if intent_category == IntentCategory.FACTUAL_QUESTION and confidence >= 0.75:
            if complexity.score < self.FAST_PATH_THRESHOLD:
                return RoutingDecision.FAST_PATH

        # High ambiguity → CLARIFY
        if complexity.ambiguity >= self.AMBIGUITY_THRESHOLD:
            return RoutingDecision.CLARIFY

        # Complexity thresholds
        if complexity.score >= self.DELIBERATE_PATH_THRESHOLD:
            return RoutingDecision.DELIBERATE_PATH

        # Low complexity → FAST_PATH
        if complexity.score < self.FAST_PATH_THRESHOLD:
            return RoutingDecision.FAST_PATH

        # Default: deliberate
        return RoutingDecision.DELIBERATE_PATH
