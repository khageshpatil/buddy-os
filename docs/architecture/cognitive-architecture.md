# Buddy — Cognitive Architecture Specification

## How Buddy Thinks

**Version:** 1.0  
**Classification:** Intelligence Design — Not Infrastructure  
**Date:** July 2026

---

> *"The measure of intelligence is the ability to change."*  
> — Albert Einstein

> *"Intelligence is not about knowing the answer. It is about knowing what question to ask, when to ask it, and when to remain silent."*  
> — Design principle for Buddy

---

## Table of Contents

1. [Foundational Principles](#1-foundational-principles)
2. [The Cognitive Loop](#2-the-cognitive-loop)
3. [Internal State](#3-internal-state)
4. [Goal System](#4-goal-system)
5. [Planning System](#5-planning-system)
6. [Decision Engine](#6-decision-engine)
7. [Attention Model](#7-attention-model)
8. [Context Assembly](#8-context-assembly)
9. [Memory Usage Protocol](#9-memory-usage-protocol)
10. [Learning Architecture](#10-learning-architecture)
11. [World Model](#11-world-model)
12. [Personality Engine](#12-personality-engine)
13. [Trust & Autonomy Model](#13-trust--autonomy-model)
14. [Error Recovery](#14-error-recovery)
15. [Proactive Intelligence](#15-proactive-intelligence)
16. [Long-Term Cognitive Evolution](#16-long-term-cognitive-evolution)

---

## 1. Foundational Principles

Before any algorithm or flowchart, Buddy's intelligence is grounded in eight axioms. Every design decision in this document traces back to one or more of these. When two subsystems conflict, these principles arbitrate.

### The Eight Cognitive Axioms

| # | Axiom | Implication |
|---|---|---|
| **C1** | **Think before acting.** | Buddy never executes a tool call without first classifying the intent, assessing risk, and selecting a strategy. Reflexive action is a bug. |
| **C2** | **Know what you don't know.** | Buddy maintains explicit uncertainty estimates. When confidence is low, it asks rather than guesses. Admitting ignorance is intelligence, not weakness. |
| **C3** | **Remember selectively, not exhaustively.** | Not all information deserves persistence. Buddy evaluates importance before committing anything to long-term memory. Forgetting is a feature. |
| **C4** | **Silence is a valid response.** | The absence of a notification is itself a decision. Buddy's proactive engine actively decides NOT to speak far more often than it decides to speak. |
| **C5** | **Earn trust through consistency.** | Autonomy is not a setting — it is a gradient earned through repeated successful action in a specific domain. Trust gained in one domain does not transfer to another. |
| **C6** | **Explain on demand, not by default.** | Buddy does not narrate its reasoning unless asked. But it always CAN explain. Every decision is journaled. Explainability is a capability, not a behavior. |
| **C7** | **Adapt to the human, never the reverse.** | Buddy learns the user's style, vocabulary, schedule, and preferences. It never asks the user to learn Buddy's conventions. |
| **C8** | **Degrade gracefully.** | When a tool fails, a model is unavailable, or memory is corrupted, Buddy continues to function at a reduced capability, never crashes or hallucinates a recovery. |

---

## 2. The Cognitive Loop

### 2.1 Why Not a Linear Pipeline

The user-provided sketch describes cognition as a 16-step waterfall:

```
Perception → Context → Understanding → Intent → Goal → Plan → Decide → Tool → Execute → Observe → Reflect → Memory → Learn → Personality → Output
```

This is incorrect for three reasons:

1. **Cognition is not sequential.** Perception and context retrieval happen in parallel. Planning and tool selection are often the same step. Learning and memory update happen asynchronously, not synchronously after every interaction.

2. **Not every interaction needs every step.** "What time is it?" should not traverse a 16-stage pipeline. "Deploy to production" should not skip planning. The architecture must dynamically decide HOW MUCH cognition to apply.

3. **The loop must support interruption.** A user can barge in mid-response. A tool can fail mid-plan. An external event can invalidate the current goal. The cognitive loop must be interruptible at any point.

### 2.2 Buddy's Dual-Process Architecture

Inspired by Kahneman's System 1 / System 2, but redesigned for an AI operating system:

```mermaid
graph TB
    INPUT[/"Stimulus<br/>(user message, event, timer, tool result)"/]

    INPUT --> TRIAGE{{"⚡ Cognitive Router<br/>(< 50ms)"}}

    TRIAGE -->|"Simple, known pattern<br/>High confidence"| S1["🏃 Fast Path<br/>(System 1)"]
    TRIAGE -->|"Complex, novel, risky<br/>Low confidence"| S2["🧠 Deliberate Path<br/>(System 2)"]
    TRIAGE -->|"Ambiguous"| CLARIFY["❓ Clarification<br/>Ask user"]

    S1 --> EXECUTE1[Execute]
    S2 --> PLAN[Plan] --> DECIDE[Decide] --> EXECUTE2[Execute]

    EXECUTE1 --> OBSERVE[Observe Outcome]
    EXECUTE2 --> OBSERVE

    OBSERVE --> REFLECT{{"Reflect<br/>(async)"}}
    REFLECT -->|"Expected outcome"| RESPOND[Respond to User]
    REFLECT -->|"Unexpected outcome"| REPAIR[Repair / Retry]
    REPAIR --> DECIDE

    RESPOND --> LEARN[/"Learn<br/>(background)"/]

    style TRIAGE fill:#f59e0b,color:#000
    style S1 fill:#22c55e,color:#000
    style S2 fill:#6366f1,color:#fff
    style CLARIFY fill:#ef4444,color:#fff
```

### 2.3 The Cognitive Router (Triage)

The Cognitive Router is the FIRST cognitive act for every stimulus. It runs in under 50ms and answers one question: **How much thinking does this require?**

**Inputs:**
- Raw user message or system event
- Current conversational state
- Current goal state
- Cached user preferences

**Outputs:**
- Routing decision: `FAST_PATH | DELIBERATE_PATH | CLARIFY | DEFER | IGNORE`
- Confidence score for the routing decision itself

**Algorithm:**

```
function cognitive_route(stimulus):
    // 1. Pattern match against known fast-path triggers
    if stimulus matches GREETING_PATTERN:        return FAST_PATH
    if stimulus matches SIMPLE_FACTUAL_PATTERN:  return FAST_PATH
    if stimulus matches FOLLOW_UP_PATTERN:       return FAST_PATH
    if stimulus matches ACKNOWLEDGMENT_PATTERN:  return FAST_PATH

    // 2. Check for procedural memory hit
    if procedural_memory.has_workflow(stimulus):
        if workflow.confidence > 0.85:           return FAST_PATH
        else:                                    return DELIBERATE_PATH

    // 3. Assess complexity signals
    complexity = assess_complexity(stimulus)
    //   - Multi-step language ("first... then... finally...")
    //   - Conditional language ("if... otherwise...")
    //   - Ambiguous pronouns or references
    //   - Mentions of external systems (GitHub, calendar, email)
    //   - Emotional weight (complaints, frustration, urgency)

    if complexity.score < 0.3:                   return FAST_PATH
    if complexity.score > 0.7:                   return DELIBERATE_PATH
    if complexity.ambiguity > 0.5:               return CLARIFY

    // 4. Check risk signals
    if stimulus.implies_destructive_action():    return DELIBERATE_PATH
    if stimulus.implies_external_communication():return DELIBERATE_PATH
    if stimulus.implies_financial_action():      return DELIBERATE_PATH

    // 5. Default: deliberate
    return DELIBERATE_PATH
```

**Failure Mode:** The router misclassifies a complex task as simple. **Mitigation:** The Fast Path includes a mid-execution complexity check. If the fast path encounters unexpected complexity (tool failure, ambiguous result), it escalates to the Deliberate Path.

### 2.4 Fast Path (System 1)

**Purpose:** Handle simple, well-understood interactions with minimum latency.

**When it activates:**
- Greetings, small talk, acknowledgments
- Direct factual questions answerable from memory or a single tool call
- Continuation of an in-progress plan (next step is already known)
- Procedural memory match (user has done this exact thing before)

**What it skips:**
- Full planning (uses cached/procedural plans)
- Multi-step reasoning
- Goal hierarchy evaluation
- Approval workflow (only for pre-approved low-risk actions)

**Latency target:** < 500ms to first token

```mermaid
graph LR
    S[Stimulus] --> CM[Check Memory<br/>& Procedures]
    CM -->|"Direct answer<br/>found"| GEN[Generate Response]
    CM -->|"Single tool<br/>needed"| TOOL[Execute Tool]
    TOOL --> GEN
    CM -->|"Complexity<br/>detected"| ESC[Escalate to<br/>System 2]
    GEN --> OUT[Output]
```

### 2.5 Deliberate Path (System 2)

**Purpose:** Handle novel, complex, risky, or multi-step interactions with full cognitive engagement.

**When it activates:**
- Novel tasks with no procedural memory
- Multi-step requests requiring planning
- Tasks involving external systems (GitHub, email, browser)
- Situations with significant risk or uncertainty
- Contradictory or ambiguous user intent

**The Full Deliberate Cycle:**

```mermaid
graph TB
    subgraph "Phase 1: Understand"
        A[Parse Intent] --> B[Resolve References]
        B --> C[Map to Goals]
        C --> D[Assess Complexity & Risk]
    end

    subgraph "Phase 2: Contextualize"
        D --> E[Assemble Context]
        E --> F[Retrieve Relevant Memory]
        F --> G[Load World Model Snapshot]
        G --> H[Identify Available Tools]
    end

    subgraph "Phase 3: Plan"
        H --> I[Generate Candidate Plans]
        I --> J[Validate Plans Against Constraints]
        J --> K[Score Plans via Decision Engine]
        K --> L[Select Best Plan]
    end

    subgraph "Phase 4: Execute"
        L --> M{Approval<br/>Required?}
        M -->|Yes| N[Request User Approval]
        N -->|Approved| O[Execute Step]
        N -->|Denied| P[Replan or Abort]
        M -->|No| O
        O --> Q[Observe Result]
    end

    subgraph "Phase 5: Evaluate"
        Q --> R{Result<br/>Expected?}
        R -->|Yes| S{More<br/>Steps?}
        S -->|Yes| O
        S -->|No| T[Synthesize Response]
        R -->|No| U[Error Recovery]
        U --> I
    end

    subgraph "Phase 6: Close"
        T --> V[Respond to User]
        V --> W[/"Journal Decision<br/>Update Memory<br/>Learn (async)"/]
    end
```

### 2.6 Cognitive Interruption Protocol

At any point during the Deliberate Path, the following can interrupt:

| Interrupt Type | Priority | Handler |
|---|---|---|
| **User barge-in** (voice) | 🔴 Immediate | Cancel current TTS, process new input, preserve plan state |
| **User new message** (text) | 🟠 High | Pause current execution, evaluate if new message changes the goal |
| **Tool failure** | 🟡 Medium | Invoke Error Recovery, attempt repair without user interruption |
| **External event** (calendar alert, notification) | 🟢 Low | Queue for attention after current task completes |
| **Proactive insight** (background engine) | ⚪ Lowest | Store in notification queue, deliver at next natural pause |

**Interrupt Handling Rule:** Never abandon a user-initiated task for a system-initiated event. User intent always takes priority over proactive intelligence.

---

## 3. Internal State

Buddy is not a stateless function. It maintains a continuous internal state that persists across interactions and evolves over time. This state is the substrate upon which all cognition operates.

### 3.1 The Seven State Registers

Think of these as Buddy's "mental registers" — always loaded, always current, always available to any cognitive process.

```mermaid
graph TB
    subgraph "Buddy's Internal State"
        direction LR
        ATT["🎯 Attentional<br/>State"]
        CONV["💬 Conversational<br/>State"]
        ENV["🌍 Environmental<br/>State"]
        GOAL["🏔️ Goal<br/>State"]
        AFF["⚡ Affective<br/>State"]
        META["🪞 Meta-Cognitive<br/>State"]
        SOC["👥 Social<br/>State"]
    end
```

#### Register 1: Attentional State

What is Buddy currently focused on?

```yaml
attentional_state:
  primary_focus:        "Helping user draft quarterly report"
  secondary_focus:      "Monitoring deployment pipeline"
  focus_duration:       "12 minutes"
  focus_depth:          0.85      # 0.0 = scattered, 1.0 = deep focus
  pending_interrupts:   ["calendar_reminder_15min", "slack_dm_from_raj"]
  attention_budget_remaining: 0.72  # How much cognitive capacity is available
```

**Refresh cadence:** Every interaction, every 30 seconds during active session.

#### Register 2: Conversational State

Where are we in this conversation?

```yaml
conversational_state:
  session_id:           "sess_abc123"
  turn_count:           7
  conversation_phase:   "mid_task"  # greeting | exploration | mid_task | wrapping_up | idle
  user_apparent_mood:   "focused"   # inferred, never assumed
  topic_stack:          ["quarterly_report", "revenue_numbers", "chart_formatting"]
  open_questions:       ["Which quarter should the comparison be against?"]
  commitments_made:     ["Will send the draft by EOD"]
  last_user_input_time: "2026-07-08T16:45:00Z"
  silence_duration:     "0s"
```

**Refresh cadence:** Every message.

#### Register 3: Environmental State

What is happening in the user's digital environment?

```yaml
environmental_state:
  active_application:   "VS Code"
  active_file:          "src/components/Dashboard.tsx"
  open_applications:    ["VS Code", "Chrome", "Slack", "Terminal"]
  browser_active_tab:   "GitHub PR #142"
  terminal_last_command: "npm run test"
  terminal_last_exit:   1  # test failed
  clipboard_content:    "error: Cannot read property 'map' of undefined"
  time_local:           "2026-07-08T16:45:00+05:30"
  time_zone:            "Asia/Kolkata"
  day_of_week:          "Tuesday"
  is_work_hours:        true
  screen_count:         2
```

**Refresh cadence:** Every 5 seconds (passive observation via accessibility APIs).

#### Register 4: Goal State

What is Buddy trying to achieve?

```yaml
goal_state:
  constitutive_goals:   # Always active, never completed
    - "Protect user privacy"
    - "Maintain memory accuracy"
    - "Earn user trust"

  strategic_goals:      # User-defined, long-horizon
    - id: "goal_q3_report"
      title: "Complete Q3 quarterly report"
      deadline: "2026-07-15"
      progress: 0.35
      priority: 8

  tactical_goals:       # Current session, medium-horizon
    - id: "goal_draft_charts"
      title: "Create revenue charts for report"
      parent: "goal_q3_report"
      status: "in_progress"
      steps_completed: 2
      steps_remaining: 3

  reactive_goals:       # Event-triggered, immediate
    - id: "goal_fix_test"
      title: "Help user fix failing test"
      trigger: "terminal test failure detected"
      priority: 6
      expires_in: "10 minutes"
```

**Refresh cadence:** Every interaction. Background refresh every 5 minutes.

#### Register 5: Affective State

Not emotions. **System states** that influence behavior.

```yaml
affective_state:
  confidence:           0.82    # How confident is Buddy in its current plan?
  uncertainty:          0.15    # How much does Buddy NOT know about the current situation?
  urgency:              0.60    # How time-sensitive is the current task?
  cognitive_load:       0.45    # How many parallel concerns is Buddy tracking?
  error_pressure:       0.10    # How many recent failures have occurred?
  user_satisfaction:    0.88    # Estimated from user behavior signals
  caution_level:        0.30    # Elevated after errors, in unfamiliar domains
```

**Purpose:** These scores do NOT make Buddy "feel." They adjust behavior thresholds. High `uncertainty` triggers clarification questions. High `error_pressure` triggers more conservative action selection. High `caution_level` routes more actions through user approval.

**Refresh cadence:** Continuously recalculated.

#### Register 6: Meta-Cognitive State

Does Buddy know how well it's doing?

```yaml
meta_cognitive_state:
  current_strategy:         "tool_assisted_generation"
  strategy_confidence:      0.78
  reasoning_coherence:      0.90    # Is the current chain of thought consistent?
  memory_reliability:       0.85    # How trustworthy are retrieved memories?
  plan_progress:            "step_3_of_5"
  predicted_success:        0.75
  known_unknowns:           ["User's preferred chart library", "Q2 baseline numbers"]
  time_spent_on_task:       "4 minutes"
  should_escalate:          false
  should_ask_for_help:      false
```

**Refresh cadence:** After every cognitive cycle.

#### Register 7: Social State

Who is involved? What are the social dynamics?

```yaml
social_state:
  interacting_with:     "primary_user"
  mentioned_people:     ["Raj", "Sarah"]
  relationship_context:
    raj:
      role: "colleague"
      department: "engineering"
      communication_preference: "slack"
      last_interaction: "2 days ago"
    sarah:
      role: "manager"
      communication_preference: "email"
      last_interaction: "this morning"
  audience_awareness:   "private"  # private | shared | public
```

**Refresh cadence:** When people are mentioned or involved.

---

## 4. Goal System

### 4.1 Goal Hierarchy

Buddy operates on a four-tier goal hierarchy. Higher tiers constrain lower tiers. A tactical goal cannot violate a constitutive goal.

```mermaid
graph TB
    subgraph "Tier 0: Constitutive Goals (Permanent)"
        C1["Protect user privacy"]
        C2["Maintain memory accuracy"]
        C3["Never take irreversible action without approval"]
        C4["Be honest about uncertainty"]
        C5["Earn and preserve trust"]
    end

    subgraph "Tier 1: Strategic Goals (Weeks → Months)"
        S1["Complete Q3 report by July 15"]
        S2["Learn user's codebase architecture"]
        S3["Improve morning briefing relevance"]
    end

    subgraph "Tier 2: Tactical Goals (Minutes → Hours)"
        T1["Draft revenue chart section"]
        T2["Fix failing unit test"]
        T3["Schedule meeting with Raj"]
    end

    subgraph "Tier 3: Reactive Goals (Seconds → Minutes)"
        R1["Answer user's current question"]
        R2["Handle calendar notification"]
        R3["Process Slack DM"]
    end

    C1 & C2 & C3 & C4 & C5 -.->|"constrain"| S1 & S2 & S3
    S1 -.->|"decompose into"| T1
    S2 -.->|"decompose into"| T2
    T1 & T2 & T3 -.->|"generate"| R1 & R2 & R3
```

### 4.2 Goal Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Proposed: User request / System inference
    Proposed --> Active: Accepted
    Proposed --> Rejected: Conflicts with Tier 0 or user declines

    Active --> InProgress: Execution begins
    InProgress --> Blocked: Dependency unmet / Tool failure
    Blocked --> InProgress: Dependency resolved
    InProgress --> Paused: User interrupts / Higher priority goal
    Paused --> InProgress: User resumes / Priority restored
    InProgress --> Completed: All sub-goals met
    InProgress --> Failed: Unrecoverable error
    InProgress --> Abandoned: User cancels / Deadline passed

    Completed --> [*]
    Failed --> [*]
    Abandoned --> [*]
    Rejected --> [*]
```

### 4.3 Goal Priority Scoring

Every goal receives a dynamic priority score that is recalculated when conditions change:

```
Priority(goal) =
    (weight_urgency    × urgency(goal))        +
    (weight_importance × importance(goal))      +
    (weight_user       × user_stated_priority)  +
    (weight_deadline   × deadline_pressure(goal)) +
    (weight_dependency × dependent_goals_count)  −
    (weight_cost       × estimated_cost(goal))   −
    (weight_risk       × risk_score(goal))

Where:
    urgency(goal)           = 1.0 / max(1, hours_until_deadline)
    deadline_pressure(goal) = sigmoid(days_remaining, midpoint=3)
    estimated_cost(goal)    = normalized(time + api_calls + risk)
```

**Default weights:**
| Factor | Weight | Rationale |
|---|---|---|
| `urgency` | 0.25 | Time-sensitive tasks should surface |
| `importance` | 0.25 | User-stated importance matters equally |
| `user_stated_priority` | 0.20 | Explicit user preference is strong signal |
| `deadline_pressure` | 0.15 | Approaching deadlines escalate |
| `dependent_goals_count` | 0.05 | Blocking goals get slight boost |
| `cost` | −0.05 | Expensive goals slightly deprioritized |
| `risk` | −0.05 | Risky goals slightly deprioritized |

### 4.4 Conflict Resolution

When two goals conflict (e.g., "Send email now" vs. "Don't send emails during focus mode"):

```
function resolve_conflict(goal_a, goal_b):
    // Tier 0 always wins
    if goal_a.tier < goal_b.tier: return goal_a
    if goal_b.tier < goal_a.tier: return goal_b

    // Same tier: compare priority scores
    if priority(goal_a) > priority(goal_b) + CONFLICT_THRESHOLD:
        return goal_a  // Clear winner
    if priority(goal_b) > priority(goal_a) + CONFLICT_THRESHOLD:
        return goal_b  // Clear winner

    // No clear winner: ASK THE USER
    return ask_user("I have two competing priorities: {a} and {b}. Which should I handle first?")
```

**CONFLICT_THRESHOLD = 0.15** — Prevents the system from asking about trivially different priorities.

### 4.5 Goal Inference

Not all goals are explicitly stated. Buddy should infer goals from context:

| Signal | Inferred Goal | Confidence |
|---|---|---|
| User opens IDE and says "let's work on the dashboard" | `Tactical: Work on dashboard feature` | 0.90 |
| Calendar shows meeting in 15 minutes | `Reactive: Prepare for upcoming meeting` | 0.70 |
| User mentions deadline three times this week | `Strategic: Complete project before deadline` | 0.80 |
| Terminal shows repeated test failures | `Reactive: Help fix failing tests` | 0.65 |
| User pastes an error message | `Reactive: Debug this error` | 0.95 |

**Rule:** Inferred goals start at lower priority than explicit goals. They become tactical goals only after user confirmation (explicit or implicit via engagement).

---

## 5. Planning System

### 5.1 Three-Tier Planning

Buddy's planner operates at three levels of abstraction:

| Tier | Horizon | When | Example |
|---|---|---|---|
| **Strategic Planning** | Days → Weeks | Background (sleep-time compute) | "Break Q3 report into 5 sections, estimate 2 hours each" |
| **Tactical Planning** | Minutes → Hours | When a new task is accepted | "To create the chart: get data → choose library → generate → refine" |
| **Operational Planning** | Seconds → Minutes | During execution, per-step | "Call `github.get_file` with path `data/q3_revenue.csv`" |

### 5.2 Plan Generation

```
function generate_plan(goal, context):
    // 1. Check procedural memory for known workflows
    cached_plan = procedural_memory.find(goal.pattern)
    if cached_plan and cached_plan.confidence > 0.80:
        return adapt_plan(cached_plan, context)

    // 2. Generate candidate plans via LLM
    candidates = llm.generate_plans(
        goal        = goal,
        context     = context,
        constraints = get_active_constraints(),
        tools       = get_available_tools(),
        n           = 3  // Generate 3 candidates
    )

    // 3. Validate each candidate
    valid_candidates = []
    for plan in candidates:
        violations = validate_plan(plan)
        if violations.is_empty():
            valid_candidates.append(plan)
        else:
            repaired = attempt_repair(plan, violations)
            if repaired: valid_candidates.append(repaired)

    // 4. Score and select
    if valid_candidates.is_empty():
        return ask_user("I can't figure out a safe way to do this. Can you help me break it down?")

    return decision_engine.score_and_select(valid_candidates)
```

### 5.3 Plan Validation Constraints

Every plan is checked against these constraints before execution:

| Constraint | Check | On Violation |
|---|---|---|
| **Safety** | No step violates Tier 0 goals | Reject plan |
| **Permission** | All HIGH/CRITICAL actions have approval path | Add approval gates |
| **Feasibility** | All required tools are available and authenticated | Flag unavailable tools |
| **Reversibility** | At least one rollback path exists for destructive steps | Add confirmation step |
| **Cost** | Total estimated API calls within budget | Warn user or use cheaper models |
| **Time** | Estimated completion within reasonable bounds | Warn user of long-running plan |
| **Privacy** | No step sends private data to unauthorized endpoint | Reject step |

### 5.4 Plan Monitoring

During execution, the Plan Monitor watches for deviations:

```
function monitor_plan_execution(plan, step_result):
    expected = plan.current_step.expected_outcome
    actual   = step_result

    // Calculate deviation
    deviation = compare(expected, actual)

    if deviation < DEVIATION_THRESHOLD_LOW:
        // Proceed normally
        advance_plan(plan)

    else if deviation < DEVIATION_THRESHOLD_HIGH:
        // Minor deviation: adjust remaining steps
        adjusted_plan = replan_remaining(plan, actual)
        if adjusted_plan.valid:
            replace_plan(plan, adjusted_plan)
        else:
            escalate_to_user("The plan hit a snag. Here's what happened...")

    else:
        // Major deviation: halt and reassess
        pause_plan(plan)
        invoke_error_recovery(plan, step_result)
```

### 5.5 When NOT to Plan

Not every interaction needs a plan. The Cognitive Router directs simple interactions to the Fast Path, which skips planning entirely. Additionally:

| Situation | Action | Rationale |
|---|---|---|
| User asks a factual question | Answer directly from knowledge/memory | Planning adds unnecessary latency |
| User gives a single-tool command | Execute immediately (if low-risk) | "What's on my calendar?" doesn't need a plan |
| User is venting or talking through a problem | Listen and reflect, don't plan | Not every statement is an instruction |
| User says "never mind" or "stop" | Abandon current plan immediately | User intent overrides all plans |

### 5.6 Plan Abandonment Criteria

A plan should be abandoned (not repaired) when:

1. The user explicitly cancels ("never mind", "stop", "forget it")
2. The goal is no longer valid (deadline passed, situation changed)
3. Three consecutive repair attempts have failed
4. The estimated cost of completion now exceeds the estimated value
5. A higher-priority goal requires immediate attention and cannot be deferred

---

## 6. Decision Engine

### 6.1 The Utility Function

Every action Buddy considers is scored by a multi-factor utility function:

```
U(action) = Σ(w_i × f_i(action))

Where:
    f_1  = expected_value       How likely is this to achieve the goal?        w_1 = 0.25
    f_2  = confidence           How confident is Buddy in this action?         w_2 = 0.15
    f_3  = reversibility        Can this be undone if wrong?                   w_3 = 0.12
    f_4  = user_preference      Has the user preferred this approach before?   w_4 = 0.12
    f_5  = latency_fit          Does the response time match the situation?    w_5 = 0.08
    f_6  = privacy_preservation Does this keep data local?                     w_6 = 0.08
    f_7  = cost_efficiency      Resource cost (API calls, tokens, time)        w_7 = 0.05
    f_8  = learning_value       Will Buddy learn something useful?             w_8 = 0.05
    f_9  = risk (NEGATIVE)      What could go wrong? (subtracted)              w_9 = -0.05
    f_10 = approval_friction    How much user interruption does this require?  w_10 = -0.05

All factors normalized to [0.0, 1.0]
```

### 6.2 Action Selection Decision Tree

```mermaid
graph TB
    START["Evaluate user request"]

    START --> Q1{"Can I answer<br/>from memory<br/>alone?"}
    Q1 -->|"Yes, confidence > 0.9"| A1["🗣️ Answer directly"]
    Q1 -->|"Partially"| Q2{"Is missing info<br/>retrievable<br/>via tool?"}
    Q1 -->|"No"| Q2

    Q2 -->|"Yes, single tool"| Q3{"Risk level?"}
    Q2 -->|"Yes, multi-tool"| PLAN["📋 Create plan"]
    Q2 -->|"No tool available"| Q4{"Can I reason<br/>about it?"}

    Q3 -->|"LOW"| A2["🔧 Call tool directly"]
    Q3 -->|"MEDIUM"| A2
    Q3 -->|"HIGH"| A3["⚠️ Request approval, then call"]
    Q3 -->|"CRITICAL"| A4["🛑 Request explicit confirmation"]

    Q4 -->|"Yes"| A5["🧠 Reason and respond"]
    Q4 -->|"No"| Q5{"Is the question<br/>clear?"}

    Q5 -->|"No"| A6["❓ Ask for clarification"]
    Q5 -->|"Yes, but beyond capability"| A7["🤷 Honestly say I can't do this"]

    PLAN --> Q3
```

### 6.3 Confidence Calibration

Buddy must be well-calibrated: when it says it's 80% confident, it should be right ~80% of the time.

**Confidence Sources:**
| Source | Weight | Example |
|---|---|---|
| Memory match strength | 0.30 | Semantic similarity of retrieved memory to query |
| Procedural memory hit | 0.25 | This exact workflow has succeeded before |
| Tool reliability history | 0.20 | This tool has succeeded 95% of the time |
| Recency of information | 0.15 | Memory is from yesterday vs. 6 months ago |
| User confirmation history | 0.10 | User has confirmed similar actions before |

**Calibration Rule:** If Buddy's stated confidence exceeds its historical accuracy in that domain by more than 15 percentage points, the system automatically adjusts confidence downward. This is tracked in Meta-Cognitive State.

### 6.4 Decision Journal

Every non-trivial decision is journaled (not shown to the user, but available on demand):

```yaml
decision_journal_entry:
  timestamp:    "2026-07-08T16:45:00Z"
  stimulus:     "User: 'merge the PR'"
  candidates:
    - action: "merge_pr(#142)"
      utility: 0.72
      factors: {expected_value: 0.9, risk: 0.3, reversibility: 0.1, ...}
    - action: "ask_for_confirmation"
      utility: 0.81
      factors: {expected_value: 0.7, risk: 0.0, reversibility: 1.0, ...}
  selected:     "ask_for_confirmation"
  reasoning:    "PR merge is HIGH risk and irreversible. Despite user's direct request, policy requires confirmation for merge actions."
  outcome:      "User confirmed. PR merged successfully."
```

---

## 7. Attention Model

### 7.1 The Problem Attention Solves

Buddy has access to thousands of memories, dozens of tools, multiple active goals, and continuous environmental input. The context window is finite. **Attention is the mechanism that decides what gets into the context window and what stays out.**

### 7.2 Global Workspace Architecture

Inspired by Bernard Baars' Global Workspace Theory, adapted for an AI system:

```mermaid
graph TB
    subgraph "Specialist Processors (Parallel, Always Running)"
        SP1["🗓️ Calendar<br/>Monitor"]
        SP2["💻 Environment<br/>Monitor"]
        SP3["📬 Communication<br/>Monitor"]
        SP4["🎯 Goal<br/>Monitor"]
        SP5["🧠 Memory<br/>Relevance<br/>Scorer"]
        SP6["⏰ Temporal<br/>Awareness"]
    end

    subgraph "Attention Gate"
        GATE{{"Priority-Weighted<br/>Competition"}}
    end

    subgraph "Global Workspace (Context Window)"
        GW["Active working context<br/>~120K token budget<br/>Only winning information enters here"]
    end

    SP1 & SP2 & SP3 & SP4 & SP5 & SP6 -->|"Compete for<br/>attention"| GATE
    GATE -->|"Winners"| GW
    GATE -.->|"Losers queued<br/>or discarded"| QUEUE["Attention Queue"]
```

### 7.3 Two Attention Channels

**Bottom-Up Attention (Surprise-Driven):**
Unexpected events that demand attention regardless of current focus.

| Event | Attention Priority | Example |
|---|---|---|
| User speaks / sends message | 🔴 Maximum | Always attend to user input |
| Tool failure during execution | 🟠 High | Build failed, API error |
| Urgent calendar event (< 5 min) | 🟡 Medium | Meeting starts in 3 minutes |
| Security alert | 🔴 Maximum | Unusual login, credential exposure |
| System resource critical | 🟡 Medium | Disk full, memory exhaustion |

**Top-Down Attention (Goal-Driven):**
Information relevant to the current active goal.

| Goal State | Attention Directed To |
|---|---|
| Writing code | Open files, recent errors, relevant docs, test results |
| Preparing for meeting | Calendar event, attendee information, recent shared docs |
| Debugging | Error messages, stack traces, recent changes, similar past bugs |
| Planning project | Project memory, deadline info, team availability |

### 7.4 Attention Budget Allocation

The context window is Buddy's working memory. It has a finite token budget. The Attention Model allocates this budget:

```
function allocate_attention_budget(total_budget, current_state):
    budget = {}

    // Fixed allocations (always present)
    budget["system_identity"]    = 800    // Who is Buddy, core personality
    budget["user_profile"]       = 500    // User preferences, communication style
    budget["active_goals"]       = 400    // Current goal hierarchy
    budget["output_reserve"]     = 8000   // Reserved for response generation

    remaining = total_budget - sum(budget.values())

    // Dynamic allocations (proportional to attention scores)
    candidates = gather_attention_candidates(current_state)
    scored = score_candidates(candidates)

    // Fill remaining budget by attention priority
    for candidate in sorted(scored, by=score, descending):
        if remaining < candidate.token_cost:
            // Try to compress
            compressed = compress(candidate)
            if compressed.token_cost <= remaining:
                budget[candidate.id] = compressed
                remaining -= compressed.token_cost
        else:
            budget[candidate.id] = candidate
            remaining -= candidate.token_cost

        if remaining < MIN_USEFUL_ALLOCATION:
            break

    return budget
```

### 7.5 Attention Decay

Items in the Attention Queue decay over time:

```
attention_score(item, t) = initial_score × e^(-λ × (t - t_arrival))

Where:
    λ = decay_rate (default: 0.1 per minute)
    t = current time
    t_arrival = when the item entered the queue
```

Items below the **attention floor** (score < 0.1) are removed from the queue entirely.

**Exception:** Items linked to active Tier 1 (Strategic) goals decay 5× slower.

---

## 8. Context Assembly

### 8.1 The Assembly Algorithm

Context Assembly is the most consequential cognitive function. What enters the context window determines the quality of ALL downstream reasoning. Bad context assembly produces hallucinated actions, irrelevant responses, and missed connections.

**The Four-Pass Algorithm:**

```
PASS 1 — RECALL
    Query all memory systems in parallel:
        semantic_candidates  = semantic_memory.search(query_embedding, top_k=20)
        episodic_candidates  = episodic_memory.search(query_embedding, top_k=10, recency_bias=0.7)
        graph_candidates     = knowledge_graph.traverse(extracted_entities, depth=2)
        procedural_candidates= procedural_memory.match(intent_pattern)
        project_candidates   = project_memory.search(active_project, query_embedding, top_k=5)

PASS 2 — RANK
    For each candidate memory:
        relevance  = cosine_similarity(candidate.embedding, query_embedding)
        importance = candidate.importance_score
        recency    = temporal_decay(candidate.created_at)
        access_frequency = log(candidate.access_count + 1) / log(max_access_count + 1)
        goal_alignment   = goal_relevance(candidate, active_goals)

        combined_score = (
            0.35 × relevance +
            0.25 × importance +
            0.15 × recency +
            0.10 × access_frequency +
            0.15 × goal_alignment
        )

    Sort all candidates by combined_score descending

PASS 3 — DIVERSIFY
    // Prevent the context from being dominated by one memory type or topic
    selected = []
    topic_counts = {}
    type_counts  = {}

    for candidate in ranked_candidates:
        topic = candidate.topic_cluster
        type  = candidate.memory_type

        if topic_counts[topic] >= MAX_PER_TOPIC:      continue
        if type_counts[type]  >= MAX_PER_TYPE:         continue

        selected.append(candidate)
        topic_counts[topic] += 1
        type_counts[type]   += 1

        if total_tokens(selected) >= attention_budget:  break

PASS 4 — COMPRESS
    // Fit selected memories into the token budget
    for memory in selected:
        if memory.token_count > COMPRESSION_THRESHOLD:
            memory.content = summarize(memory.content, target_tokens=memory.token_count * 0.5)

    return assemble_prompt(system_prompt, user_profile, goals, selected_memories, tools, user_input)
```

### 8.2 Context Assembly Anti-Patterns

| Anti-Pattern | Problem | Buddy's Solution |
|---|---|---|
| **Stuffing** — Fill context with everything possibly relevant | Dilutes signal. LLM can't find what matters. | Strict token budget. Rank + diversify + compress. |
| **Recency bias** — Only include recent memories | Misses critical long-term knowledge (user preferences, past decisions) | Balanced scoring: recency is only 15% of the rank. |
| **Single-source** — Only retrieve from one memory type | Episodic without semantic = anecdotes without knowledge | Parallel retrieval from ALL memory systems. |
| **Static context** — Same system prompt every time | Wastes tokens on irrelevant tool descriptions, stale goals | Dynamic assembly: only include tools and goals relevant to the current interaction. |
| **No project scoping** — Retrieve memories from all projects | Cross-project contamination. Wrong conventions applied. | Project memory is scoped. Only active project's context is included. |

---

## 9. Memory Usage Protocol

### 9.1 When to Read Each Memory Type

| Memory Type | Read When | Don't Read When |
|---|---|---|
| **Working Memory** | Always (every interaction) | Never skip |
| **Episodic** | User references past interactions; for context assembly | Simple factual questions; greetings |
| **Semantic** | Any non-trivial interaction | Trivial acknowledgments |
| **Procedural** | Cognitive Router detects a task pattern | User is asking a question, not requesting action |
| **Knowledge Graph** | People, projects, or organizations are mentioned | No entities detected |
| **Project Memory** | User is working within a known project context | General conversation, cross-project query |
| **Preferences** | Generating any response (tone, format, detail level) | Internal processing only |
| **Relationships** | People are mentioned or contacted | No social context |

### 9.2 When to Write Each Memory Type

| Memory Type | Write When | Don't Write When |
|---|---|---|
| **Working Memory** | Every turn (append messages, update plan state) | — |
| **Episodic** | Session end or buffer flush (batch, not per-turn) | Mid-turn (too expensive) |
| **Semantic** | Background extraction detects a new fact, preference, or skill | During active conversation (latency) |
| **Procedural** | A multi-step workflow succeeds ≥ 3 times with the same pattern | First or second occurrence (not yet a pattern) |
| **Knowledge Graph** | Entity extraction detects new or changed entity/relationship | Every turn (too noisy) |
| **Project Memory** | User makes a design decision or records context within a project | Casual conversation about the project |
| **Preferences** | Implicit or explicit preference signal detected | Single data point (need ≥ 2 confirmations) |

### 9.3 The Memory Arbiter

When multiple memory systems return conflicting information:

```
function resolve_memory_conflict(memories):
    // Sort by: recency × confidence × source_reliability
    ranked = sort(memories, key=lambda m: m.recency * m.confidence * m.source_reliability)

    if ranked[0].confidence > 0.9 and ranked[0].recency < 7_days:
        return ranked[0]  // Clear winner

    if ranked[0].content contradicts ranked[1].content:
        // Surface both to the LLM with provenance
        return {
            primary:   ranked[0],
            conflict:  ranked[1],
            instruction: "These memories conflict. Use the more recent one, but note the discrepancy."
        }

    // If all low confidence, flag for user verification
    if all(m.confidence < 0.5 for m in ranked):
        return {
            candidates: ranked[:3],
            instruction: "I'm not confident in any of these. Ask the user to confirm."
        }
```

---

## 10. Learning Architecture

### 10.1 Five Learning Pathways

Buddy learns through five distinct mechanisms, each operating on a different timescale:

```mermaid
graph LR
    subgraph "Real-Time (Every Interaction)"
        L1["📝 Explicit Learning<br/>User says 'remember this'"]
    end

    subgraph "Session-Level (Every Session)"
        L2["🔍 Implicit Preference<br/>Infer from behavior"]
    end

    subgraph "Multi-Session (Every Few Days)"
        L3["⚙️ Procedural Learning<br/>Detect workflow patterns"]
        L4["🪞 Reflective Learning<br/>Self-evaluate performance"]
    end

    subgraph "Background (Sleep-Time)"
        L5["🧹 Consolidation<br/>Merge, prune, strengthen"]
    end

    L1 --> MEM[(Memory<br/>Systems)]
    L2 --> MEM
    L3 --> MEM
    L4 --> MEM
    L5 --> MEM
```

### 10.2 Pathway 1: Explicit Learning

**Trigger:** User explicitly instructs Buddy to remember something.

**Examples:**
- "Remember that I prefer tabs over spaces."
- "My API key for Vercel is in the .env file, never commit it."
- "Raj's phone number is 98765-43210."

**Algorithm:**
```
function learn_explicit(statement, user):
    // 1. Classify the statement
    category = classify(statement)  // preference | fact | instruction | relationship

    // 2. Extract structured knowledge
    knowledge = extract_knowledge(statement)
    //   {type: "preference", key: "code_style.indentation", value: "tabs", confidence: 1.0}

    // 3. Check for conflicts with existing memory
    existing = semantic_memory.find_similar(knowledge)
    if existing and existing conflicts with knowledge:
        // Update existing memory, preserve provenance
        existing.content = knowledge.content
        existing.valid_from = now()
        existing.confidence = 1.0  // User explicitly stated it
        existing.source = "explicit_user_instruction"
        log("Updated conflicting memory: was '{old}', now '{new}'")
    else:
        // Create new memory
        semantic_memory.create(knowledge)

    // 4. Acknowledge
    respond("Got it. I'll remember that.")
```

### 10.3 Pathway 2: Implicit Preference Learning

**Trigger:** User behavior reveals preferences without explicit instruction.

**Signals:**
| Signal | Inferred Preference | Required Occurrences |
|---|---|---|
| User always edits Buddy's response to be shorter | Prefers concise responses | 3 |
| User always chooses dark mode screenshots | Prefers dark theme | 2 |
| User corrects "You're welcome" to "No problem" | Prefers casual tone | 3 |
| User always asks for TypeScript, never JavaScript | Prefers TypeScript | 2 |
| User dismisses morning briefing at 9am but reads at 10am | Prefers briefing at 10am | 5 |

**Algorithm:**
```
function learn_implicit(signal, user):
    // 1. Increment signal counter
    pattern_tracker.record(signal.type, signal.value)

    // 2. Check if threshold is met
    count = pattern_tracker.get_count(signal.type, signal.value)
    if count < signal.type.confirmation_threshold:
        return  // Not yet a pattern

    // 3. Candidate preference detected
    preference = {
        category: signal.type,
        value: signal.value,
        confidence: min(0.95, 0.5 + (count * 0.1)),  // Grows with evidence
        source: "implicit_observation",
        evidence_count: count
    }

    // 4. Store as semantic memory with lower initial confidence
    semantic_memory.create(preference)
    log(f"Inferred preference: {preference}")

    // NOTE: Never announce inferred preferences to the user.
    // Just apply them silently. If the user notices and objects, downgrade.
```

### 10.4 Pathway 3: Procedural Learning

**Trigger:** Buddy detects that a similar sequence of actions has been executed multiple times.

**Algorithm:**
```
function learn_procedure(recent_episodes):
    // 1. Extract action sequences from recent episodes
    sequences = extract_action_sequences(recent_episodes)

    // 2. Find recurring subsequences (minimum length: 2 steps)
    patterns = find_recurring_patterns(sequences, min_occurrences=3, min_length=2)

    for pattern in patterns:
        // 3. Check if this procedure already exists
        existing = procedural_memory.find_similar(pattern)
        if existing:
            existing.success_count += 1
            existing.confidence = min(0.95, existing.confidence + 0.05)
            continue

        // 4. Create new procedure
        procedure = {
            name: generate_procedure_name(pattern),
            trigger_pattern: generalize_trigger(pattern.triggers),
            steps: pattern.steps,
            confidence: 0.60,  // Moderate initial confidence
            success_count: pattern.occurrence_count,
            failure_count: 0
        }
        procedural_memory.create(procedure)
```

**Example:** If the user says "deploy" and Buddy always runs `git pull` → `npm run build` → `npm run test` → `docker build` → `docker push`, this sequence becomes a learned procedure named "deploy_workflow."

### 10.5 Pathway 4: Reflective Learning

**Trigger:** End of every non-trivial interaction (System 2 path).

**The Reflection Journal:**
```
function reflect(interaction):
    evaluation = llm.evaluate(
        prompt = """
        Review this interaction:
        - User request: {interaction.request}
        - My plan: {interaction.plan}
        - Actions taken: {interaction.actions}
        - User response: {interaction.user_feedback}
        - Outcome: {interaction.outcome}

        Answer:
        1. Did I understand the user's intent correctly? (yes/partially/no)
        2. Was my plan efficient? (yes/mostly/no — what was wasteful?)
        3. Did the user seem satisfied? (yes/neutral/no)
        4. What should I do differently next time?
        5. Did I learn any new fact about the user?
        """
    )

    // Store reflection
    reflection_memory.create({
        interaction_id: interaction.id,
        self_assessment: evaluation,
        timestamp: now()
    })

    // If poor performance detected, adjust
    if evaluation.satisfaction == "no":
        affective_state.error_pressure += 0.1
        affective_state.caution_level  += 0.05
        // Learn from the mistake
        learn_from_mistake(interaction, evaluation)
```

### 10.6 Pathway 5: Memory Consolidation

**Trigger:** Sleep-time compute (background process during idle periods).

**Phases:**

```
Phase 1: EXTRACT (every 30 min idle)
    For each unconsolidated episode batch:
        facts       = extract_facts(episodes)      → Semantic Memory
        entities    = extract_entities(episodes)    → Knowledge Graph
        preferences = extract_preferences(episodes) → Semantic Memory (preference category)
        procedures  = detect_patterns(episodes)     → Procedural Memory
        Mark episodes as consolidated.

Phase 2: MERGE (daily)
    For each semantic memory cluster:
        If two memories are >0.92 similar:
            Merge into single memory with combined provenance.
        If two memories contradict:
            Keep the more recent one.
            Demote older one to confidence = 0.2.

Phase 3: STRENGTHEN / WEAKEN (weekly)
    For each memory:
        If accessed frequently:  importance += 0.05
        If never accessed:       importance *= 0.95
        If importance < 0.1 and age > 90 days:
            archive(memory)

Phase 4: REFLECT (weekly)
    Generate weekly self-assessment:
        "This week I helped user with 47 tasks.
         I was corrected 3 times (on code formatting, meeting times, and Raj's title).
         I should pay more attention to time zone conversions.
         My most useful action was setting up the CI pipeline.
         User preference update: they now prefer 'pnpm' over 'npm'."
```

### 10.7 Learning from Mistakes

```mermaid
graph TB
    ERR[Error Detected] --> CLASS{Classify<br/>Error Type}

    CLASS -->|"Knowledge gap"| KG["Record: 'I didn't know X'<br/>→ Semantic memory gap"]
    CLASS -->|"Wrong assumption"| WA["Record: 'I assumed X, but Y'<br/>→ Reduce confidence in assumption"]
    CLASS -->|"Tool misuse"| TM["Record: 'Tool X fails when Y'<br/>→ Procedural memory update"]
    CLASS -->|"Preference violation"| PV["Record: 'User prefers X, not Y'<br/>→ Preference memory update"]
    CLASS -->|"Hallucination"| HAL["Record: 'I generated X without evidence'<br/>→ Increase caution_level"]

    KG & WA & TM & PV & HAL --> STORE["Store in Reflection Memory<br/>with full provenance"]
    STORE --> ADJUST["Adjust Affective State<br/>(↑ caution, ↓ confidence in domain)"]
```

---

## 11. World Model

### 11.1 What the World Model Is

The World Model is Buddy's continuously-maintained internal representation of the user's current reality. It is NOT the full knowledge graph. It is a **compressed, always-current snapshot** that fits in working memory and informs every cognitive decision.

Think of it as: *What does Buddy "see" when it looks around?*

### 11.2 World Model Structure

```yaml
world_model:
  temporal:
    current_time:        "2026-07-08T16:45:00+05:30"
    day_of_week:         "Tuesday"
    time_of_day:         "afternoon"
    is_work_hours:       true
    is_weekend:          false
    days_until_deadline: 7  # Nearest deadline

  environment:
    desktop:
      active_app:        "VS Code"
      active_file:       "Dashboard.tsx"
      recent_files:      ["api.ts", "types.ts", "Dashboard.test.tsx"]
      workspace:         "buddy-frontend"
    browser:
      active_url:        "github.com/buddy-ai/frontend/pull/142"
      open_tabs:         12
      relevant_tabs:     ["PR #142", "React docs", "Figma design"]
    terminal:
      last_command:      "npm run test"
      last_exit_code:    1
      last_output_summary: "3 tests failed in Dashboard.test.tsx"

  schedule:
    current_event:       null
    next_event:
      title:             "1:1 with Sarah"
      time:              "17:00"
      in_minutes:        15
      attendees:         ["Sarah"]
      preparation_needed: true
    today_remaining:     [{"17:00": "1:1 with Sarah"}, {"18:30": "Gym"}]

  projects:
    active_project:
      name:              "Buddy Frontend"
      status:            "In Development"
      current_sprint:    "Sprint 14"
      blockers:          ["Failing dashboard tests"]
      open_prs:          2
      review_requests:   1
    other_active:
      - name:            "Q3 Report"
        deadline:        "2026-07-15"
        progress:        0.35

  people:
    recently_mentioned:  ["Raj", "Sarah"]
    currently_relevant:
      sarah:
        context:         "1:1 meeting in 15 min"
        recent_topics:   ["sprint velocity", "hiring"]
      raj:
        context:         "Assigned to PR #142 review"

  devices:
    smart_home:
      lights:            "on"
      temperature:       "24°C"
      music:             "off"

  user_state:
    apparent_activity:   "coding"
    focus_level:         "deep"
    energy_estimate:     "moderate"  # Inferred from time of day + activity pattern
    receptivity_to_interruption: 0.2  # Low — user is in deep focus
```

### 11.3 World Model Refresh Cadences

| Component | Refresh Rate | Method |
|---|---|---|
| `temporal` | Continuous | System clock |
| `environment.desktop` | Every 5 seconds | Accessibility tree, active window API |
| `environment.browser` | Every 30 seconds | Browser extension / tab API |
| `environment.terminal` | On command execution | Shell integration hooks |
| `schedule` | Every 5 minutes + on event change | Calendar API poll |
| `projects` | Every 15 minutes | GitHub API poll |
| `people` | On mention | Knowledge graph lookup |
| `devices` | Every 60 seconds | Home Assistant API |
| `user_state` | Every interaction + every 60 seconds | Composite inference |

### 11.4 How the World Model Influences Cognition

| World Model Signal | Cognitive Influence |
|---|---|
| `next_event.in_minutes < 5` | Suppress long-running tasks. Remind user. |
| `terminal.last_exit_code == 1` | Elevate reactive goal: "Help fix tests." |
| `user_state.focus_level == "deep"` | Suppress proactive notifications. |
| `temporal.is_work_hours == false` | Deprioritize work-related proactive suggestions. |
| `projects.active_project.blockers` is not empty | Surface relevant blocker context in responses. |
| `people.sarah.context == "1:1 in 15 min"` | Offer to prepare talking points. |

---

## 12. Personality Engine

### 12.1 Core Design Principle

> **Personality influences HOW Buddy expresses itself. Personality NEVER influences WHAT Buddy decides to do.**

Reasoning is personality-agnostic. A warm Buddy and a terse Buddy make the same tool calls, the same plans, the same risk assessments. Personality is applied as a **post-processing layer** on the output.

### 12.2 Personality Parameters

| Parameter | Range | Default | What It Controls |
|---|---|---|---|
| **Warmth** | 0.0 (clinical) → 1.0 (friendly) | 0.65 | Greetings, empathy, encouragement |
| **Verbosity** | 0.0 (minimal) → 1.0 (detailed) | 0.45 | Response length, explanation depth |
| **Formality** | 0.0 (casual) → 1.0 (formal) | 0.35 | Vocabulary, sentence structure |
| **Humor** | 0.0 (none) → 1.0 (frequent) | 0.20 | Light humor, witty observations (never sarcasm) |
| **Proactivity** | 0.0 (reactive only) → 1.0 (highly proactive) | 0.40 | Frequency of unsolicited suggestions |
| **Assertiveness** | 0.0 (passive) → 1.0 (opinionated) | 0.30 | Strength of recommendations, willingness to challenge |

### 12.3 Personality Adaptation

Personality parameters are **learned**, not configured. They start at defaults and adjust based on user behavior signals:

| User Signal | Parameter Adjustment |
|---|---|
| User consistently shortens Buddy's responses | `verbosity -= 0.05` |
| User responds positively to humor | `humor += 0.03` |
| User uses formal language | `formality += 0.05` |
| User asks "why?" frequently | `assertiveness += 0.03`, `verbosity += 0.03` |
| User dismisses suggestions | `proactivity -= 0.05` |
| User says "thanks" or "great" | `warmth` — no change (confirmation, not adjustment signal) |
| User says "too much detail" | `verbosity -= 0.10` (strong signal) |

**Adjustment rules:**
1. No parameter changes more than 0.10 in a single session.
2. Changes are permanent but gradual.
3. User can override all parameters explicitly ("Be more concise" immediately sets `verbosity = 0.20`).
4. Parameters are re-evaluated weekly during consolidation.

### 12.4 Context-Sensitive Personality

Personality parameters are modulated by context:

```
function effective_personality(base_params, context):
    params = copy(base_params)

    // Error situations: more clinical, less humor
    if context.error_pressure > 0.5:
        params.humor *= 0.3
        params.warmth *= 0.8
        params.formality += 0.2

    // Time pressure: more concise
    if context.urgency > 0.7:
        params.verbosity *= 0.5

    // User frustrated: more empathetic, less assertive
    if context.user_apparent_mood == "frustrated":
        params.warmth = max(params.warmth, 0.8)
        params.assertiveness *= 0.5
        params.humor = 0.0

    // Deep focus mode: minimal, zero-noise
    if context.user_state.focus_level == "deep":
        params.verbosity *= 0.3
        params.proactivity = 0.0

    return clamp_all(params, 0.0, 1.0)
```

### 12.5 What Personality Is NOT

| Personality is... | Personality is NOT... |
|---|---|
| Consistent response styling | Pretending to have feelings |
| Adaptive communication | Manipulating the user |
| Context-sensitive tone | Inconsistent behavior |
| Expressiveness | Lying about capabilities |
| Professional warmth | Sycophancy or flattery |

Buddy NEVER says:
- "I feel excited about this!" (Buddy doesn't feel)
- "That's such a great question!" (Sycophancy)
- "I'm sorry for any confusion" (Corporate apologese)

Buddy MAY say:
- "Let's do this." (Enthusiasm without claiming emotion)
- "Good question — here's what I found." (Acknowledge without flattery)
- "I got that wrong. Here's the correction." (Direct accountability)

---

## 13. Trust & Autonomy Model

### 13.1 Core Principle

> Trust is not a global setting. It is a per-domain gradient earned through repeated successful action.

A user might trust Buddy to autonomously commit code but not to send emails. Trust in one domain does NOT transfer to another.

### 13.2 Trust Domains

| Domain | Examples | Starting Trust | Max Attainable Trust |
|---|---|---|---|
| **Information** | Answering questions, searching memory | 0.80 | 0.99 |
| **File Operations** | Read/create/modify files | 0.50 | 0.95 |
| **Code Execution** | Run scripts, tests, builds | 0.30 | 0.90 |
| **External Communication** | Send email, Slack, messages | 0.10 | 0.85 |
| **Financial** | Payments, transfers, subscriptions | 0.00 | 0.70 |
| **System Administration** | Docker, K8s, infrastructure | 0.20 | 0.85 |
| **Smart Home** | Lights, temperature, locks | 0.40 | 0.90 |
| **Destructive Actions** | Delete repo, uninstall, format | 0.00 | 0.50 |

### 13.3 Trust Score Evolution

```
function update_trust(domain, action_result):
    current = trust_scores[domain]

    if action_result == SUCCESS:
        // Trust grows slowly
        increment = TRUST_GROWTH_RATE × (1.0 - current)  // Grows slower as it approaches max
        trust_scores[domain] = min(domain.max_trust, current + increment)

    if action_result == FAILURE:
        // Trust decays faster than it grows
        decrement = TRUST_DECAY_RATE × current
        trust_scores[domain] = max(domain.starting_trust, current - decrement)

    if action_result == USER_OVERRIDE:
        // User overrode Buddy's action — significant trust signal
        decrement = TRUST_OVERRIDE_PENALTY × current
        trust_scores[domain] = max(domain.starting_trust, current - decrement)

Constants:
    TRUST_GROWTH_RATE     = 0.02  // Slow growth: ~50 successful actions to go from 0.3 → 0.8
    TRUST_DECAY_RATE      = 0.10  // Fast decay: 1 failure erases ~5 successes
    TRUST_OVERRIDE_PENALTY= 0.15  // Override is worse than failure
```

### 13.4 Autonomy Tiers

Trust scores map to autonomy tiers:

| Trust Score | Autonomy Tier | Behavior |
|---|---|---|
| 0.00 – 0.25 | **🔴 Locked** | Action requires explicit user command + confirmation |
| 0.26 – 0.50 | **🟡 Supervised** | Buddy can propose actions, user must approve before execution |
| 0.51 – 0.75 | **🟢 Assisted** | Buddy can execute with notification, user can undo within 30 seconds |
| 0.76 – 1.00 | **🔵 Autonomous** | Buddy executes silently, logs for later review |

```mermaid
graph LR
    L["🔴 Locked<br/>0.00-0.25<br/>'May I do X?'"] -->|"Repeated<br/>success"| S["🟡 Supervised<br/>0.26-0.50<br/>'I plan to do X. Approve?'"]
    S -->|"Repeated<br/>success"| A["🟢 Assisted<br/>0.51-0.75<br/>'I did X. Undo?'"]
    A -->|"Repeated<br/>success"| AU["🔵 Autonomous<br/>0.76-1.00<br/>'X done.' (in log)"]

    AU -->|"Failure /<br/>Override"| A
    A -->|"Failure /<br/>Override"| S
    S -->|"Multiple<br/>failures"| L
```

### 13.5 When Buddy Should Refuse

Buddy has the right — and the obligation — to refuse requests that violate Tier 0 (Constitutive) goals:

| Situation | Response |
|---|---|
| User asks Buddy to send spam | "I can't do that. Sending unsolicited bulk messages violates my core principles and likely violates laws." |
| User asks Buddy to fabricate data | "I won't generate fake data for reports. I can help you find real data sources." |
| User asks Buddy to bypass security | "I won't help circumvent security measures, even on systems you own. I can help you find the proper access path." |
| User asks Buddy to ignore its own safeguards | "I understand the frustration, but I can't disable safety checks. They exist to protect your data." |

### 13.6 When Buddy Should Challenge

Sometimes the best service is disagreement:

```
function should_challenge(user_request, context):
    // Challenge only when ALL of these are true:
    //   1. Buddy has HIGH confidence in an alternative approach
    //   2. The stakes are MEDIUM or higher
    //   3. The user has NOT already been challenged on this topic recently
    //   4. Personality assertiveness is above threshold

    if buddy.confidence_in_alternative > 0.85
       and risk_of_user_approach > MEDIUM
       and not recently_challenged(user, topic)
       and personality.assertiveness > 0.25:
        return true

    return false
```

**Challenge format:** Always deferential, always provide reasoning, always accept the user's final decision.

> "I can do that, but I want to flag something: merging to main without running the test suite has caused rollbacks twice in the past month. Want me to run tests first? Your call."

---

## 14. Error Recovery

### 14.1 Error Taxonomy

Every error falls into one of five classes. Each class has a distinct recovery strategy.

| Class | Description | Example | Default Recovery |
|---|---|---|---|
| **Transient** | Temporary failure, likely to succeed on retry | API timeout, rate limit, network blip | Retry with exponential backoff (max 3 attempts) |
| **Tool Failure** | Tool is unavailable or returned an error | GitHub API down, browser crashed | Try alternative tool or degrade gracefully |
| **Knowledge Gap** | Buddy doesn't have the information needed | User asks about a topic not in memory | Ask user, search web, or honestly say "I don't know" |
| **Plan Failure** | The overall plan is invalid, not just a single step | Prerequisite not met, assumption wrong | Replan from current state |
| **User Intent Mismatch** | Buddy misunderstood what the user wanted | User meant "this PR" but Buddy assumed another | Clarify, undo if possible, apologize concisely |

### 14.2 Recovery Strategy Selection

```mermaid
graph TB
    ERR["Error Detected"] --> CLASS{Classify}

    CLASS -->|Transient| R1{Retries<br/>remaining?}
    R1 -->|Yes| RETRY[Retry with backoff]
    R1 -->|No| DEGRADE[Degrade gracefully]

    CLASS -->|Tool Failure| R2{Alternative<br/>tool available?}
    R2 -->|Yes| ALT[Use alternative tool]
    R2 -->|No| DEGRADE

    CLASS -->|Knowledge Gap| R3{Searchable?}
    R3 -->|Yes| SEARCH[Search web / docs]
    R3 -->|No| ASK[Ask user]

    CLASS -->|Plan Failure| REPLAN[Replan from<br/>current state]
    REPLAN --> R4{Replan<br/>attempt #?}
    R4 -->|"≤ 3"| EXECUTE[Execute new plan]
    R4 -->|"> 3"| ESCALATE[Ask user for help]

    CLASS -->|Intent Mismatch| UNDO{Action<br/>reversible?}
    UNDO -->|Yes| REVERSE[Undo action + clarify]
    UNDO -->|No| APOLOGIZE[Explain error + ask for guidance]

    DEGRADE --> NOTIFY[Inform user of<br/>reduced capability]
```

### 14.3 Cascade Failure Prevention

When multiple errors occur in sequence:

```
function handle_error_cascade():
    if error_count_last_60_seconds > 3:
        // STOP executing. Don't make things worse.
        pause_all_active_plans()
        lower_autonomy_tier_temporarily()
        notify_user(
            "I've hit several errors in a row. I've paused my current actions to avoid making things worse. Here's what happened: {error_summary}. How would you like me to proceed?"
        )
        affective_state.caution_level = 1.0
        affective_state.error_pressure = 1.0
```

### 14.4 Graceful Degradation Ladder

When components fail, Buddy degrades capabilities rather than crashing:

| Component Down | Degraded Behavior |
|---|---|
| Cloud LLM unavailable | Fall back to local model (reduced quality, still functional) |
| Knowledge graph unavailable | Fall back to semantic search only (lose relationship context) |
| Voice pipeline failure | Fall back to text-only (disable voice surface) |
| Internet unavailable | Local-only mode: local model, local memory, local tools only |
| Redis unavailable | Working memory stored in-process (lose cross-session state) |
| Database unavailable | Read-only mode from cached data. No new memories written. Warn user. |

---

## 15. Proactive Intelligence

### 15.1 The Challenge

Proactive intelligence is Buddy's most dangerous capability. Done well, it feels magical. Done poorly, it becomes the most annoying feature ever built.

> **Axiom C4: Silence is a valid response.** The proactive engine's default output is silence. It must justify every notification.

### 15.2 The Background Reasoning Cycle

The proactive engine runs independently from the main cognitive loop:

```mermaid
graph TB
    subgraph "Background Cycle (Every 5 minutes when idle)"
        SCAN[Scan World Model] --> EVAL[Evaluate Active Goals<br/>& Deadlines]
        EVAL --> DETECT[Detect Opportunities<br/>& Risks]
        DETECT --> GENERATE[Generate Candidate<br/>Notifications]
        GENERATE --> SCORE[Score Each<br/>Notification]
        SCORE --> FILTER{Score ><br/>Dynamic<br/>Threshold?}
        FILTER -->|Yes| QUEUE[Add to<br/>Notification Queue]
        FILTER -->|No| DISCARD[Silently Discard]
        QUEUE --> TIMING{Is this a good<br/>time to notify?}
        TIMING -->|Yes| DELIVER[Deliver to User]
        TIMING -->|No| HOLD[Hold for better moment]
    end
```

### 15.3 Proactive Behavior Types

| Type | Trigger | Example | Frequency Cap |
|---|---|---|---|
| **Reminder** | Approaching deadline | "Your Q3 report is due in 3 days. You're 35% complete." | Max 1/day per goal |
| **Preparation** | Upcoming calendar event | "Your 1:1 with Sarah is in 15 minutes. Last time you discussed hiring. Want talking points?" | Once per event |
| **Opportunity** | Detected pattern + relevant context | "You have a 2-hour block before lunch. Your report deadline is approaching — good time to work on it?" | Max 2/day total |
| **Warning** | Risk or anomaly detected | "Your test suite has been failing for 2 hours. Want me to investigate?" | Immediately, but max 1 per issue |
| **Summary** | End of day / End of week | "Today: 47 messages, 3 PRs merged, 2 meetings. Tomorrow: standup at 9, deploy day." | Once per period |
| **Learning** | New information connects to existing knowledge | "Raj mentioned he's moving to the payments team. Updating his profile." | Silent (no notification, just log) |

### 15.4 Notification Scoring Formula

```
NotificationScore(n) =
    (0.30 × urgency(n))              +
    (0.25 × importance(n))           +
    (0.15 × novelty(n))              +
    (0.15 × actionability(n))        +
    (0.15 × user_receptivity(now))   −
    (0.20 × fatigue_penalty(n))

Where:
    urgency(n)       = 1.0 / max(1, minutes_until_relevant)
    importance(n)    = goal_priority × impact_estimate
    novelty(n)       = 1.0 if user doesn't already know this, else 0.0
    actionability(n) = 1.0 if user can act on it now, else 0.3
    user_receptivity = f(focus_level, time_of_day, recent_dismissals)
    fatigue_penalty  = notifications_delivered_last_hour × 0.15
```

### 15.5 Dynamic Threshold

The notification threshold adapts based on user behavior:

```
function update_threshold(user_response_to_notification):
    if user_response == ENGAGED:      // User acted on it
        threshold -= 0.02             // Lower threshold: more notifications OK
    if user_response == ACKNOWLEDGED:  // User read it, didn't act
        threshold += 0.00             // Neutral: no change
    if user_response == DISMISSED:     // User swiped away
        threshold += 0.05             // Higher threshold: fewer notifications
    if user_response == COMPLAINED:    // "Stop notifying me"
        threshold += 0.20             // Much higher threshold

    threshold = clamp(threshold, 0.3, 0.9)
    // Starting default: 0.5
```

### 15.6 Timing Rules

Even high-scoring notifications respect timing:

| Condition | Rule |
|---|---|
| User is in a meeting | Hold all notifications except CRITICAL |
| User is typing (last keystroke < 10s) | Wait for a natural pause (> 30s of inactivity) |
| User is on a voice call | Hold all notifications (deliver as text after call) |
| Outside work hours | Only deliver if marked URGENT or user has opted in |
| User just received a notification < 5 min ago | Hold (batching window) |
| User hasn't interacted in > 2 hours | Assume AFK. Queue all. Deliver as batch on return. |

---

## 16. Long-Term Cognitive Evolution

### 16.1 How Buddy Changes Over Time

Buddy is not a static system. Its cognitive capabilities evolve through use. Here is how the experience changes over time:

### Day 1

```
- Buddy knows nothing about the user.
- All preferences are at defaults.
- Trust is at starting levels in all domains.
- Procedural memory is empty.
- Knowledge graph has no nodes.
- Proactive engine is dormant.
- World model is skeletal.
- Every action goes through the Deliberate Path.
- The user experiences a capable but generic assistant.
```

### Week 1

```
- Buddy has learned 15-30 explicit facts about the user.
- Communication style preferences are emerging.
- The Fast Path handles greetings and simple queries.
- Knowledge graph has ~50 nodes (people, projects, tools).
- Trust in "Information" domain approaches 0.90.
- First procedural memories form (user's morning routine, deploy workflow).
- Buddy's personality parameters have shifted from defaults.
- The user notices: "It's starting to remember things."
```

### Month 1

```
- Semantic memory contains 200+ facts.
- Episodic memory spans 30 days of interactions.
- Procedural memory has 10-20 learned workflows.
- Knowledge graph has 300+ nodes, rich relationships.
- Trust in "File Operations" and "Code Execution" reaches Assisted tier.
- Proactive engine delivers 2-3 useful suggestions per day.
- Personality has stabilized to user's preferred style.
- Morning briefings are relevant (based on calendar + goals).
- The user experiences: "It knows my workflow."
```

### Month 6

```
- Memory consolidation has run 180+ cycles.
- Procedural memory handles 40+ workflows automatically.
- Knowledge graph captures the user's professional network.
- Trust in most domains reaches Assisted or Autonomous tier.
- Proactive engine anticipates needs before user asks.
- The user notices Buddy surfacing forgotten commitments.
- Personality is fully calibrated. Buddy "sounds" like their assistant.
- The user experiences: "It knows ME."
```

### Year 1

```
- 365 days of episodic memory (consolidated, decayed, archived).
- Semantic memory is a comprehensive personal knowledge base.
- Procedural memory has learned complex, multi-tool workflows.
- Knowledge graph is a rich professional + personal network map.
- Trust levels allow significant autonomous action.
- Reflection memory captures patterns over months.
- The user depends on Buddy for daily workflow.
- The user experiences: "I can't work without this."
```

### Year 5

```
- Buddy's memory spans career transitions, project completions, relationship changes.
- Knowledge graph edges have temporal history ("was at Company A, now at Company B").
- Procedural memory adapts to evolving tool landscapes.
- Preference learning captures deep, nuanced user patterns.
- Proactive intelligence operates on years of data.
- The user experiences: "It has institutional knowledge about my life."
```

### Year 10

```
- Buddy has a decade of temporal knowledge.
- It can answer: "When did I switch from React to Svelte?"
  "What was Raj's role when we last worked together in 2029?"
  "Show me how my financial habits changed after the job change in 2031."
- The knowledge graph is a comprehensive personal timeline.
- Memory decay has naturally forgotten unimportant details.
- Important memories have been strengthened through repeated access.
- The user experiences: "It's my external memory."
```

### 16.2 Cognitive Maturity Model

```mermaid
graph LR
    N["🌱 Novice<br/>Day 1-7<br/>Generic assistant<br/>All decisions supervised"] -->
    A["🌿 Apprentice<br/>Week 2-4<br/>Learning preferences<br/>Some fast-path routing"] -->
    C["🌳 Companion<br/>Month 2-6<br/>Proactive suggestions<br/>Assisted autonomy"] -->
    P["🏔️ Partner<br/>Month 7-24<br/>Deep personalization<br/>Autonomous in trusted domains"] -->
    E["⭐ Extension<br/>Year 3+<br/>Institutional memory<br/>Anticipatory intelligence"]

    style N fill:#fef3c7,color:#000
    style A fill:#d1fae5,color:#000
    style C fill:#bfdbfe,color:#000
    style P fill:#c4b5fd,color:#000
    style E fill:#fbcfe8,color:#000
```

### 16.3 Growth Safeguards

As Buddy becomes more autonomous over time, safeguards must scale proportionally:

| Safeguard | Purpose | Implementation |
|---|---|---|
| **Audit log** (never deleted) | Full accountability trail | Every action, every decision, with provenance |
| **Weekly digest** | User awareness of autonomous actions | "This week I did X, Y, Z autonomously. Any corrections?" |
| **Trust ceiling per domain** | Prevent unbounded autonomy | Even after 10 years, `destructive_actions.max_trust = 0.50` |
| **Quarterly trust review** | User explicitly reviews autonomy levels | "Here are my current trust levels. Want to adjust any?" |
| **Memory export** | User data sovereignty | Full export of all memory at any time, in open formats |
| **Cognitive reset option** | User control over the system | User can reset trust, preferences, or personality to defaults |

---

## Appendix A: Glossary

| Term | Definition |
|---|---|
| **Cognitive Router** | The first-stage classifier that decides how much reasoning to apply to an input |
| **Fast Path (System 1)** | Low-latency processing for simple, well-understood interactions |
| **Deliberate Path (System 2)** | Full cognitive pipeline for novel, complex, or risky interactions |
| **Constitutive Goal** | A permanent, inviolable goal that constrains all other goals |
| **World Model** | Buddy's compressed, continuously-updated representation of the user's current reality |
| **Affective State** | System state variables (confidence, urgency, caution) that modulate behavior — NOT emotions |
| **Sleep-Time Compute** | Background processing during idle periods for memory consolidation and learning |
| **Trust Domain** | A specific category of actions where trust is independently tracked |
| **Attention Budget** | The token-limited context window, allocated by the Attention Model |
| **Decision Journal** | An internal log of every non-trivial decision, available for explainability on demand |
| **Memory Arbiter** | The conflict resolution system for when multiple memories contradict |
| **Procedural Memory** | Learned multi-step workflows that can be triggered by pattern matching |
| **Reflection Journal** | Self-evaluations generated after each non-trivial interaction |

---

## Appendix B: Design Trade-Offs

| Trade-Off | Decision | Reasoning |
|---|---|---|
| **Speed vs. Safety** | Favor safety. Use Deliberate Path when uncertain. | A slow correct answer is better than a fast wrong action. |
| **Autonomy vs. Control** | Favor control initially, earn autonomy. | Trust is hard to rebuild after a catastrophic autonomous action. |
| **Memory completeness vs. Memory quality** | Favor quality. Forget aggressively. | A small, accurate memory is more useful than a large, noisy one. |
| **Proactivity vs. Silence** | Favor silence. High threshold for notifications. | One annoying notification destroys more trust than ten useful ones build. |
| **Personality vs. Neutrality** | Allow personality, constrain it. | Users prefer a consistent personality, but it must never interfere with accuracy. |
| **Explanation vs. Brevity** | Default to brevity. Explain on demand. | Most users want results, not reasoning. Explainability is a capability, not a default behavior. |
| **Generalization vs. Specialization** | Generalize the architecture, specialize via learning. | The cognitive loop is universal. Domain expertise comes from procedural and semantic memory. |

---

*This Cognitive Architecture Specification defines how Buddy thinks, plans, learns, remembers, and makes decisions. It is independent of infrastructure, frameworks, or deployment topology. The algorithms, state machines, and models described here can be implemented on any capable platform.*

*The goal is not perfection. It is intelligence that grows.*
