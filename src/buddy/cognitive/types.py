"""
Buddy Cognitive — Core Data Types.

Defines the types used throughout the cognitive engine:

- ``Intent``: Parsed user intent with category and confidence
- ``RoutingDecision``: The Cognitive Router output (FAST_PATH / DELIBERATE_PATH / CLARIFY / DEFER / IGNORE)
- ``ComplexitySignals``: Structural signals used to assess request complexity
- ``RiskLevel``: Action risk classification
- ``GoalStatus``: Goal lifecycle states
- ``Goal``: A structured unit of work with priority scoring
- ``PlanStep``: A single executable step in a plan
- ``Plan``: An ordered sequence of PlanSteps toward a Goal
- ``CognitiveContext``: Snapshot of internal state used by all cognitive modules

Architecture Reference:
    - Cognitive Architecture §2: "The Cognitive Loop"
    - Cognitive Architecture §4: "Goal System"
    - Cognitive Architecture §5: "Planning System"
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

# ── Routing ───────────────────────────────────────────────────────────────


class RoutingDecision(str, enum.Enum):
    """
    Output of the Cognitive Router triage step (Cognitive Architecture §2.3).

    FAST_PATH       — Simple, pattern-matched; handle without full planning (<500ms)
    DELIBERATE_PATH — Complex / novel / risky; requires full planning cycle
    CLARIFY         — Ambiguous; ask the user a targeted question before proceeding
    DEFER           — Low-priority; queue for later processing
    IGNORE          — Noise / irrelevant; discard
    """

    FAST_PATH = "fast_path"
    DELIBERATE_PATH = "deliberate_path"
    CLARIFY = "clarify"
    DEFER = "defer"
    IGNORE = "ignore"


class IntentCategory(str, enum.Enum):
    """High-level taxonomy of user intents."""

    GREETING = "greeting"
    FACTUAL_QUESTION = "factual_question"
    TASK_REQUEST = "task_request"
    CLARIFICATION = "clarification"
    ACKNOWLEDGMENT = "acknowledgment"
    CORRECTION = "correction"
    FEEDBACK = "feedback"
    FOLLOW_UP = "follow_up"
    COMMAND = "command"
    CONVERSATION = "conversation"
    UNKNOWN = "unknown"


class RiskLevel(str, enum.Enum):
    """Risk tier for an action or plan step (Cognitive Architecture §13)."""

    LOW = "low"  # Read-only, reversible, local only
    MEDIUM = "medium"  # Writes to local FS, creates artifacts
    HIGH = "high"  # External communication, network calls, API writes
    CRITICAL = "critical"  # Irreversible, financial, destructive


@dataclass
class Intent:
    """Parsed user intent with classification and confidence."""

    category: IntentCategory
    confidence: float  # 0.0 to 1.0
    raw_text: str
    entities: dict[str, Any] = field(default_factory=dict)
    is_multi_step: bool = False
    mentions_external_system: bool = False
    inferred_risk: RiskLevel = RiskLevel.LOW


@dataclass
class ComplexitySignals:
    """
    Structural complexity signals extracted from raw text (Cognitive Architecture §2.3).
    Used by the CognitiveRouter to decide routing.
    """

    score: float = 0.0  # 0.0 (trivial) to 1.0 (maximally complex)
    ambiguity: float = 0.0  # Pronoun/reference ambiguity 0.0–1.0
    is_multi_step: bool = False
    is_conditional: bool = False
    mentions_external: bool = False
    is_destructive: bool = False
    token_count: int = 0


# ── Goals ─────────────────────────────────────────────────────────────────


class GoalStatus(str, enum.Enum):
    """Goal lifecycle states (Cognitive Architecture §4.2)."""

    PROPOSED = "proposed"
    ACTIVE = "active"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    ABANDONED = "abandoned"
    REJECTED = "rejected"


class GoalTier(int, enum.Enum):
    """Four-tier goal hierarchy (Cognitive Architecture §4.1)."""

    CONSTITUTIVE = 0  # Always active; permanent constraints
    STRATEGIC = 1  # Weeks → months
    TACTICAL = 2  # Minutes → hours
    REACTIVE = 3  # Seconds → minutes


@dataclass
class Goal:
    """A structured unit of work with priority scoring (Cognitive Architecture §4)."""

    title: str
    tier: GoalTier = GoalTier.REACTIVE
    status: GoalStatus = GoalStatus.PROPOSED
    id: str = field(default_factory=lambda: f"goal_{uuid.uuid4().hex[:10]}")
    parent_id: str | None = None
    priority: float = 0.5  # Computed: 0.0 to 1.0
    importance: float = 0.5
    urgency: float = 0.5
    risk: RiskLevel = RiskLevel.LOW
    deadline: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)

    def compute_priority(self) -> float:
        """Simplified priority scoring from Cognitive Architecture §4.3."""
        urgency_score = self.urgency * 0.25
        importance_score = self.importance * 0.25
        risk_penalty = {"low": 0.0, "medium": 0.02, "high": 0.05, "critical": 0.10}
        risk_deduction = risk_penalty.get(self.risk.value, 0.0)
        self.priority = min(1.0, urgency_score + importance_score - risk_deduction)
        return self.priority

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "tier": self.tier.value,
            "status": self.status.value,
            "parent_id": self.parent_id,
            "priority": self.priority,
            "importance": self.importance,
            "urgency": self.urgency,
            "risk": self.risk.value,
            "deadline": self.deadline.isoformat() if self.deadline else None,
            "created_at": self.created_at.isoformat(),
            "metadata": self.metadata,
        }


# ── Plans ─────────────────────────────────────────────────────────────────


class StepStatus(str, enum.Enum):
    """Lifecycle state of a single plan step."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class PlanStep:
    """A single executable unit in a Plan."""

    description: str
    tool: str | None = None  # Optional MCP tool name (e.g. "filesystem.read")
    tool_args: dict[str, Any] = field(default_factory=dict)
    status: StepStatus = StepStatus.PENDING
    id: str = field(default_factory=lambda: f"step_{uuid.uuid4().hex[:8]}")
    result: Any = None
    error: str | None = None
    risk: RiskLevel = RiskLevel.LOW
    requires_approval: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "description": self.description,
            "tool": self.tool,
            "tool_args": self.tool_args,
            "status": self.status.value,
            "result": self.result,
            "error": self.error,
            "risk": self.risk.value,
            "requires_approval": self.requires_approval,
        }


@dataclass
class Plan:
    """An ordered list of PlanSteps toward a Goal."""

    goal_id: str
    steps: list[PlanStep] = field(default_factory=list)
    id: str = field(default_factory=lambda: f"plan_{uuid.uuid4().hex[:10]}")
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    confidence: float = 0.8

    @property
    def current_step(self) -> PlanStep | None:
        for step in self.steps:
            if step.status == StepStatus.PENDING:
                return step
        return None

    @property
    def is_complete(self) -> bool:
        return all(s.status in (StepStatus.COMPLETED, StepStatus.SKIPPED) for s in self.steps)

    @property
    def has_failed(self) -> bool:
        return any(s.status == StepStatus.FAILED for s in self.steps)

    @property
    def progress(self) -> float:
        if not self.steps:
            return 0.0
        done = sum(1 for s in self.steps if s.status in (StepStatus.COMPLETED, StepStatus.SKIPPED))
        return done / len(self.steps)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "goal_id": self.goal_id,
            "steps": [s.to_dict() for s in self.steps],
            "confidence": self.confidence,
            "created_at": self.created_at.isoformat(),
            "progress": self.progress,
            "is_complete": self.is_complete,
        }


# ── Cognitive Context ─────────────────────────────────────────────────────


@dataclass
class CognitiveContext:
    """
    Snapshot of Buddy's internal state for a single cognitive cycle.

    Passed between cognitive modules as a shared read context.
    """

    session_id: str = "default_session"
    user_message: str = ""
    routing_decision: RoutingDecision | None = None
    intent: Intent | None = None
    complexity: ComplexitySignals | None = None
    active_goal: Goal | None = None
    active_plan: Plan | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
