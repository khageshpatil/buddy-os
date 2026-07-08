# Buddy Kernel Specification v1.0

## The Runtime Operating System

**Version:** 1.0  
**Scope:** Runtime behavior, scheduling, coordination, lifecycle, fault tolerance  
**Depends on:** Cognitive Architecture Specification (final, not duplicated)  
**Does NOT cover:** Infrastructure, databases, frameworks, deployment

---

> *The cognitive architecture defines WHAT Buddy thinks.*  
> *The kernel defines WHEN, WHERE, and HOW RELIABLY it thinks.*

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Kernel Principles](#2-kernel-principles)
3. [Kernel Lifecycle](#3-kernel-lifecycle)
4. [Executive Controller](#4-executive-controller)
5. [Scheduler](#5-scheduler)
6. [Event Bus](#6-event-bus)
7. [Module Runtime](#7-module-runtime)
8. [State Manager](#8-state-manager)
9. [Context Switch Engine](#9-context-switch-engine)
10. [Interrupt Controller](#10-interrupt-controller)
11. [Background Runtime](#11-background-runtime)
12. [Execution Runtime](#12-execution-runtime)
13. [Resource Manager](#13-resource-manager)
14. [Observability Model](#14-observability-model)
15. [Plugin Runtime](#15-plugin-runtime)
16. [Failure Model](#16-failure-model)
17. [Testing Strategy](#17-testing-strategy)
18. [Future Evolution](#18-future-evolution)

---

## 1. Executive Summary

The Buddy Kernel is the runtime engine that executes the Cognitive Architecture. It is to Buddy what the Linux kernel is to Linux: the layer that manages processes, schedules work, handles interrupts, allocates resources, and ensures the system runs continuously and reliably.

The kernel does NOT think. It does not plan, reason, or decide. Those responsibilities belong to the cognitive modules defined in the Cognitive Architecture Specification. The kernel's job is to **schedule** those modules, **route** events to them, **protect** them from each other's failures, and **ensure** the system never fully stops.

### What the Kernel Manages

```mermaid
graph TB
    subgraph "Buddy Kernel"
        EC["Executive<br/>Controller"]
        SCH["Scheduler"]
        EB["Event Bus"]
        SM["State Manager"]
        IC["Interrupt Controller"]
        RM["Resource Manager"]
        BR["Background<br/>Runtime"]
        ER["Execution<br/>Runtime"]
        OBS["Observability"]
        PR["Plugin<br/>Runtime"]
        FM["Failure<br/>Manager"]
        CSE["Context Switch<br/>Engine"]
    end

    subgraph "Cognitive Modules (Managed by Kernel)"
        COG1["Cognitive<br/>Router"]
        COG2["Planner"]
        COG3["Decision<br/>Engine"]
        COG4["Attention<br/>Model"]
        COG5["Memory<br/>Service"]
        COG6["Learning<br/>Engine"]
        COG7["World<br/>Model"]
        COG8["Personality<br/>Engine"]
        COG9["Trust<br/>Model"]
        COG10["Proactive<br/>Engine"]
    end

    subgraph "Surfaces (External)"
        S1["Voice"]
        S2["Desktop"]
        S3["Web"]
        S4["CLI"]
        S5["Mobile"]
    end

    S1 & S2 & S3 & S4 & S5 -->|events| EB
    EB --> EC
    EC --> SCH
    SCH --> COG1 & COG2 & COG3 & COG4 & COG5 & COG6 & COG7 & COG8 & COG9 & COG10
    SM -.-> EC
    IC -.-> EC
    RM -.-> SCH
    BR -.-> SCH
    ER -.-> SCH
    OBS -.-> EC & SCH & EB & SM
    PR -.-> ER
    FM -.-> EC
    CSE -.-> EC
```

### The Kernel Contract

The kernel guarantees the following to all cognitive modules:

| Guarantee | Description |
|---|---|
| **Message Delivery** | Every event will be delivered to its subscribed module exactly once, or the sender will be notified of failure. |
| **Isolation** | A crash in one module will not crash another module or the kernel itself. |
| **Ordering** | Events within the same priority level are processed in arrival order (FIFO within priority). |
| **Preemption** | A higher-priority event can preempt a lower-priority computation. |
| **State Recovery** | After a crash, the kernel will restore the last consistent state and resume. |
| **Resource Fairness** | No single module can monopolize CPU, memory, tokens, or API budget indefinitely. |
| **Observability** | Every event, state change, and decision is logged and traceable. |

---

## 2. Kernel Principles

| # | Principle | Implication |
|---|---|---|
| **K1** | **Event Sovereignty** | Nothing happens in Buddy except in response to an event. There is no polling loop. No module spontaneously activates. Even background processes are triggered by timer events. |
| **K2** | **Deterministic Replay** | Given the same sequence of events and the same initial state, the kernel produces the same sequence of module invocations. Non-determinism exists only inside LLM calls, which are treated as external I/O. |
| **K3** | **Crash-Only Design** | No module has a special shutdown procedure that must complete for the system to be consistent. At any instant, the kernel can kill any module and restart it from the last checkpoint without data loss. |
| **K4** | **Budget-Bounded Computation** | Every unit of work has a deadline and a resource budget. If the budget is exhausted, the work is cancelled or yielded, never allowed to run forever. |
| **K5** | **Observable by Default** | Every event emission, every state mutation, every module invocation generates a trace record. Observability is not added after the fact — it is a kernel-level guarantee. |
| **K6** | **Isolation as Structure** | Modules share nothing directly. All communication happens through the event bus. Shared state is mediated by the State Manager. There are no global variables. |
| **K7** | **Graceful Always** | The kernel never panics. Every failure path leads to a degraded-but-functional state, never to a complete halt. The only way Buddy fully stops is an explicit user shutdown command or hardware failure. |
| **K8** | **Preemption Without Corruption** | Any computation can be preempted by a higher-priority event. The preempted computation's state is saved cleanly and can be resumed or discarded. |
| **K9** | **Finite Everything** | Every queue has a max depth. Every timeout has a value. Every retry has a limit. Every budget has a ceiling. Infinity is a bug. |
| **K10** | **Kernel Stays Thin** | The kernel does not contain domain logic. It does not know what a "meeting" is. It does not know what "code" is. It routes events, schedules work, and manages resources. Cognitive modules contain ALL domain intelligence. |

---

## 3. Kernel Lifecycle

### 3.1 Boot Sequence

```mermaid
graph TB
    subgraph "Phase 0: Hardware"
        P0["Load configuration<br/>Validate environment<br/>Check dependencies"]
    end

    subgraph "Phase 1: Core Kernel"
        P1A["Initialize Event Bus"]
        P1B["Initialize State Manager"]
        P1C["Initialize Scheduler"]
        P1D["Initialize Resource Manager"]
        P1E["Initialize Observability"]
    end

    subgraph "Phase 2: State Recovery"
        P2A{"Last shutdown<br/>clean?"}
        P2A -->|Yes| P2B["Warm Start:<br/>Load latest snapshot"]
        P2A -->|No| P2C["Cold Start:<br/>Replay write-ahead log<br/>from last checkpoint"]
        P2B --> P2D["Restore Internal State<br/>Registers"]
        P2C --> P2D
    end

    subgraph "Phase 3: Module Startup"
        P3A["Start modules in<br/>dependency order"]
        P3B["Each module:<br/>init() → health_check()"]
        P3C{"All critical<br/>modules healthy?"}
        P3C -->|Yes| P3D["Kernel READY"]
        P3C -->|No| P3E["Start in<br/>DEGRADED mode"]
    end

    subgraph "Phase 4: Session Restore"
        P4A["Restore active sessions"]
        P4B["Restore working memory"]
        P4C["Restore active plans"]
        P4D["Restore goal state"]
    end

    subgraph "Phase 5: Background Activation"
        P5A["Start background runtime"]
        P5B["Schedule periodic jobs"]
        P5C["Begin accepting<br/>external events"]
    end

    P0 --> P1A --> P1B --> P1C --> P1D --> P1E --> P2A
    P2D --> P3A --> P3B --> P3C
    P3D --> P4A --> P4B --> P4C --> P4D --> P5A --> P5B --> P5C
    P3E --> P5C
```

### 3.2 Startup Modes

| Mode | Trigger | Behavior | Duration |
|---|---|---|---|
| **Cold Start** | First-ever boot, or state corruption detected | Initialize all state from defaults. No memory, no preferences, no trust. Empty world model. | 3-8 seconds |
| **Warm Start** | Normal startup after clean shutdown | Load snapshot, restore sessions, resume goals. Feels like Buddy never stopped. | 1-3 seconds |
| **Crash Recovery** | Startup after unclean shutdown | Replay write-ahead log from last checkpoint. Reconstruct in-flight state. Some in-progress work may be lost. | 3-10 seconds |
| **Degraded Start** | One or more critical modules fail to initialize | Start with available modules. Disable capabilities that depend on failed modules. Notify user. | 1-5 seconds |

### 3.3 Shutdown Protocol

```
function shutdown(reason):
    1. Stop accepting new external events
    2. Emit KERNEL_SHUTTING_DOWN event to all modules
    3. Wait up to 5 seconds for in-flight work to complete
    4. For each running module (in reverse dependency order):
        a. Send STOP signal
        b. Wait up to 2 seconds for graceful stop
        c. If not stopped: force-kill
    5. Flush State Manager (persist all dirty state)
    6. Write shutdown checkpoint to write-ahead log
    7. Flush Observability (ensure all traces are written)
    8. Release all resources
    9. Record clean shutdown marker
    10. Exit
```

### 3.4 Suspend and Resume

When the host machine sleeps or Buddy is backgrounded:

```
SUSPEND:
    1. Serialize full Internal State (all 7 registers) to snapshot
    2. Serialize all active plans, their current step, and checkpoints
    3. Serialize working memory
    4. Pause all background jobs
    5. Close external connections gracefully
    6. Write suspend marker to WAL

RESUME:
    1. Load snapshot from suspend marker
    2. Restore Internal State registers
    3. Reconnect external connections
    4. Calculate time elapsed during suspension
    5. Run "catch-up" cycle:
        - Refresh world model (calendar may have changed)
        - Check for missed events
        - Re-evaluate goal deadlines
    6. Resume background jobs
    7. Emit KERNEL_RESUMED event
```

---

## 4. Executive Controller

### 4.1 What It Is

The Executive Controller is the central coordinator of the kernel. It receives all events from the Event Bus, decides which module should handle each event, enforces execution limits, and manages the overall flow of cognition.

> [!IMPORTANT]
> The Executive Controller is NOT a God Object. It does not make decisions. It does not reason. It ROUTES events to the modules that reason and decide. Think of it as the CPU dispatcher in an OS kernel — it decides which process runs, not what the process does.

### 4.2 Responsibilities

```mermaid
graph LR
    subgraph "Executive Controller"
        R1["Route events<br/>to modules"]
        R2["Enforce execution<br/>time limits"]
        R3["Handle priority<br/>inversion"]
        R4["Manage cognitive<br/>budget per cycle"]
        R5["Coordinate<br/>context switches"]
        R6["Escalate failures<br/>to Failure Manager"]
        R7["Enforce module<br/>isolation"]
    end
```

### 4.3 The Executive Cycle

The Executive Controller runs an infinite event-processing loop:

```
function executive_loop():
    while kernel.is_running:
        // 1. Dequeue the highest-priority event
        event = scheduler.next()

        if event is null:
            idle()              // No work — run background maintenance
            continue

        // 2. Check resource budgets
        if resource_manager.budget_exceeded(event.module_target):
            event.defer(reason="resource_budget_exceeded")
            continue

        // 3. Check if this event should preempt current work
        if event.priority > current_work.priority:
            context_switch_engine.save_context(current_work)
            interrupt_controller.preempt(current_work, event)

        // 4. Route to target module
        trace_id = observability.begin_trace(event)
        try:
            deadline = compute_deadline(event)
            result = module_runtime.dispatch(
                module  = event.target_module,
                message = event.payload,
                deadline = deadline,
                trace_id = trace_id
            )

            // 5. Handle result
            if result.emits_events:
                for emitted in result.events:
                    event_bus.publish(emitted)

            if result.state_changes:
                state_manager.apply(result.state_changes)

        except ModuleTimeout:
            failure_manager.handle(event.target_module, "timeout", event)
        except ModuleCrash as e:
            failure_manager.handle(event.target_module, "crash", event, e)
        finally:
            observability.end_trace(trace_id)
```

### 4.4 Cognitive Budget

The Executive Controller enforces a **cognitive budget** per interaction cycle. This prevents runaway cognition (infinite planning loops, endless tool chains).

```
CognitiveBudget:
    max_llm_calls_per_cycle:     10      # No single interaction triggers > 10 LLM calls
    max_tool_calls_per_cycle:    20      # No single interaction triggers > 20 tool calls
    max_wall_clock_per_cycle:    60s     # No single interaction takes > 60 seconds
    max_tokens_per_cycle:        200K    # No single interaction consumes > 200K tokens
    max_replans_per_cycle:       3       # No more than 3 re-planning attempts

    on_budget_exceeded: RESPOND_WITH_PARTIAL_RESULT | ASK_USER_TO_CONTINUE
```

When a budget is about to be exceeded, the Executive Controller:

1. Signals the active cognitive module to yield
2. Collects whatever partial result exists
3. Presents the partial result to the user with an explanation
4. Offers to continue if the user approves

### 4.5 Executive Controller Interaction Map

```mermaid
sequenceDiagram
    participant EB as Event Bus
    participant EC as Executive Controller
    participant SCH as Scheduler
    participant IC as Interrupt Controller
    participant CSE as Context Switch Engine
    participant MOD as Cognitive Module
    participant SM as State Manager
    participant OBS as Observability

    EB->>EC: New event (priority=HIGH)
    EC->>SCH: Enqueue event
    EC->>IC: Check for preemption
    IC-->>EC: Preempt current work

    EC->>CSE: Save current context
    CSE->>SM: Persist context snapshot
    SM-->>CSE: Saved

    EC->>SCH: Dequeue highest priority
    SCH-->>EC: Event (priority=HIGH)
    EC->>OBS: Begin trace
    EC->>MOD: Dispatch(event, deadline=5s)
    MOD-->>EC: Result + state changes + emitted events

    EC->>SM: Apply state changes
    EC->>EB: Publish emitted events
    EC->>OBS: End trace

    EC->>CSE: Restore saved context
    CSE->>SM: Load context snapshot
    EC->>MOD: Resume previous work
```

---

## 5. Scheduler

### 5.1 Design Decision: Multi-Level Priority Queue

After evaluating event loop, actor model, task graph, and reactive scheduling, the Buddy Kernel uses a **Multi-Level Priority Queue with Aging**.

**Why this over alternatives:**

| Alternative | Problem for Buddy |
|---|---|
| Pure event loop (Node.js-style) | No priority differentiation. A background learning job could block a user's voice response. |
| Actor model (Erlang-style) | Each actor has its own mailbox with no cross-actor priority. A user interrupt can't preempt a running actor. |
| Pure task graph | Good for batch DAGs, bad for real-time interactive systems with unpredictable arrivals. |
| Reactive streams (RxJava-style) | Excellent for data pipelines, poor for mixed real-time + background workloads with preemption. |

**Selected:** Multi-Level Priority Queue with the following properties:
- 4 priority levels
- FIFO within each level
- Aging to prevent starvation
- Deadline-aware promotion
- Work-stealing for parallelism

### 5.2 Priority Levels

```
┌─────────────────────────────────────────────────────────────┐
│  LEVEL 0: CRITICAL              (processed immediately)     │
│  User input, voice barge-in, security alerts, kernel events │
├─────────────────────────────────────────────────────────────┤
│  LEVEL 1: INTERACTIVE           (processed within 500ms)    │
│  LLM calls, tool execution, response generation            │
├─────────────────────────────────────────────────────────────┤
│  LEVEL 2: BACKGROUND            (processed when available)  │
│  Memory consolidation, learning, reflection, proactive      │
├─────────────────────────────────────────────────────────────┤
│  LEVEL 3: IDLE                  (processed when idle)       │
│  Health checks, cleanup, statistics, cache warming          │
└─────────────────────────────────────────────────────────────┘
```

### 5.3 Scheduling Algorithm

```
function next() -> WorkItem:
    // 1. Always serve CRITICAL first
    if queue[CRITICAL].not_empty():
        return queue[CRITICAL].dequeue()

    // 2. Check for deadline-promoted items
    for level in [BACKGROUND, IDLE]:
        for item in queue[level]:
            if item.deadline and item.deadline - now() < PROMOTION_THRESHOLD:
                promote(item, INTERACTIVE)

    // 3. Serve INTERACTIVE with fairness constraint
    if queue[INTERACTIVE].not_empty():
        // Fairness: if BACKGROUND has been starved for > MAX_STARVATION_TIME,
        // serve one BACKGROUND item before continuing INTERACTIVE
        if queue[BACKGROUND].head_age() > MAX_STARVATION_TIME:
            return queue[BACKGROUND].dequeue()
        return queue[INTERACTIVE].dequeue()

    // 4. Serve BACKGROUND
    if queue[BACKGROUND].not_empty():
        return queue[BACKGROUND].dequeue()

    // 5. Serve IDLE
    if queue[IDLE].not_empty():
        return queue[IDLE].dequeue()

    // 6. Nothing to do
    return null

Constants:
    PROMOTION_THRESHOLD  = 2 seconds     # Promote to INTERACTIVE if deadline < 2s away
    MAX_STARVATION_TIME  = 30 seconds    # Background must be served at least once per 30s
    AGING_INCREMENT      = 1 priority level per 60 seconds of waiting
```

### 5.4 Parallel Execution

Some work can run in parallel. The scheduler supports this:

```
Parallel Execution Rules:
    1. Two BACKGROUND items can run concurrently if they touch different state domains
    2. An INTERACTIVE item can run concurrently with BACKGROUND items
    3. Two INTERACTIVE items NEVER run concurrently (serialized through the Cognitive Router)
    4. CRITICAL items preempt everything

Work Stealing:
    If a parallel executor is idle and another executor's queue has work
    at BACKGROUND or IDLE level, the idle executor steals work.

Max Parallel Executors:
    INTERACTIVE:   1 (serialized — cognitive coherence)
    BACKGROUND:    3 (parallel — independent operations)
    IDLE:          1 (single — low priority)
```

### 5.5 Scheduler Metrics

| Metric | Purpose | Alert Threshold |
|---|---|---|
| `queue_depth[level]` | How much work is waiting | CRITICAL > 0 for > 1s, INTERACTIVE > 10 |
| `wait_time_p99[level]` | How long items wait before processing | INTERACTIVE > 2s, BACKGROUND > 120s |
| `throughput[level]` | Items processed per second | INTERACTIVE < 1/s during active session |
| `starvation_events` | Times BACKGROUND was promoted due to starvation | > 5/minute |
| `preemption_count` | Times a lower-priority item was preempted | Informational |

---

## 6. Event Bus

### 6.1 Event Taxonomy

Every event in Buddy has a type, a priority, a source, and a payload. The complete event taxonomy:

```
EventCategory:
├── USER_INPUT
│   ├── text_message          (priority: CRITICAL)
│   ├── voice_utterance       (priority: CRITICAL)
│   ├── voice_barge_in        (priority: CRITICAL)
│   ├── gui_action            (priority: CRITICAL)
│   └── command               (priority: CRITICAL)
│
├── TOOL
│   ├── tool_call_requested   (priority: INTERACTIVE)
│   ├── tool_call_completed   (priority: INTERACTIVE)
│   ├── tool_call_failed      (priority: INTERACTIVE)
│   └── tool_call_timeout     (priority: INTERACTIVE)
│
├── COGNITIVE
│   ├── plan_created          (priority: INTERACTIVE)
│   ├── plan_step_completed   (priority: INTERACTIVE)
│   ├── plan_failed           (priority: INTERACTIVE)
│   ├── decision_made         (priority: INTERACTIVE)
│   ├── context_assembled     (priority: INTERACTIVE)
│   └── response_generated    (priority: INTERACTIVE)
│
├── MEMORY
│   ├── memory_read           (priority: INTERACTIVE)
│   ├── memory_written        (priority: BACKGROUND)
│   ├── memory_conflict       (priority: BACKGROUND)
│   └── consolidation_complete(priority: IDLE)
│
├── WORLD
│   ├── environment_changed   (priority: BACKGROUND)
│   ├── calendar_event        (priority: BACKGROUND, promotable)
│   ├── notification_received (priority: BACKGROUND, promotable)
│   └── device_state_changed  (priority: IDLE)
│
├── EXTERNAL
│   ├── webhook_received      (priority: BACKGROUND)
│   ├── slack_message         (priority: BACKGROUND)
│   ├── github_event          (priority: BACKGROUND)
│   └── email_received        (priority: BACKGROUND)
│
├── SYSTEM
│   ├── module_started        (priority: IDLE)
│   ├── module_stopped        (priority: INTERACTIVE)
│   ├── module_crashed        (priority: CRITICAL)
│   ├── resource_warning      (priority: INTERACTIVE)
│   ├── resource_critical     (priority: CRITICAL)
│   ├── heartbeat             (priority: IDLE)
│   └── health_check          (priority: IDLE)
│
├── KERNEL
│   ├── kernel_booting        (priority: CRITICAL)
│   ├── kernel_ready          (priority: CRITICAL)
│   ├── kernel_shutting_down  (priority: CRITICAL)
│   ├── kernel_resumed        (priority: CRITICAL)
│   └── kernel_degraded       (priority: CRITICAL)
│
└── TIMER
    ├── periodic_tick         (priority: BACKGROUND)
    ├── deadline_approaching  (priority: INTERACTIVE, promotable)
    └── scheduled_job         (priority: BACKGROUND)
```

### 6.2 Event Structure

```yaml
Event:
  id:          "evt_a1b2c3d4"           # Globally unique
  type:        "USER_INPUT.text_message" # From taxonomy
  priority:    CRITICAL                  # From taxonomy, can be overridden
  source:      "surface.desktop"         # Who emitted this event
  target:      null                      # null = broadcast, or specific module name
  payload:     { message: "...", session_id: "..." }
  timestamp:   "2026-07-08T16:45:00.123Z"
  trace_id:    "trace_x7y8z9"           # For distributed tracing
  causation_id: "evt_previous"          # What event caused this one
  deadline:    "2026-07-08T16:45:01.000Z" # null = no deadline
  retries:     0                         # How many times this has been retried
  max_retries: 3
```

### 6.3 Subscription Model

Modules subscribe to event types. The Event Bus uses a topic-based pub/sub model:

```
Subscriptions:
    cognitive_router:    [USER_INPUT.*]
    planner:             [COGNITIVE.plan_*, TOOL.tool_call_completed, TOOL.tool_call_failed]
    memory_service:      [MEMORY.*, COGNITIVE.response_generated]
    learning_engine:     [MEMORY.memory_written, COGNITIVE.decision_made]
    world_model:         [WORLD.*, TIMER.periodic_tick]
    attention_model:     [USER_INPUT.*, WORLD.*, EXTERNAL.*]
    trust_model:         [TOOL.tool_call_completed, TOOL.tool_call_failed, COGNITIVE.decision_made]
    proactive_engine:    [TIMER.scheduled_job, WORLD.calendar_event]
    personality_engine:  [COGNITIVE.response_generated]
    voice_pipeline:      [USER_INPUT.voice_*, COGNITIVE.response_generated]
    failure_manager:     [SYSTEM.module_crashed, TOOL.tool_call_failed, SYSTEM.resource_critical]
    plugin_runtime:      [SYSTEM.module_*, TOOL.tool_call_*]
```

### 6.4 Backpressure

When a module's incoming event queue exceeds its capacity:

```
function handle_backpressure(module, queue_depth):
    if queue_depth > MODULE_QUEUE_WARNING:
        observability.metric("queue_backpressure", module.name, queue_depth)

    if queue_depth > MODULE_QUEUE_CRITICAL:
        // Strategy 1: Drop lowest-priority events
        dropped = module.queue.drop_below_priority(BACKGROUND)
        observability.warn(f"Dropped {dropped} low-priority events for {module.name}")

    if queue_depth > MODULE_QUEUE_MAX:
        // Strategy 2: Apply back-pressure to publishers
        event_bus.throttle_publishers_for(module.name)
        observability.error(f"Backpressure applied to {module.name}")

Constants:
    MODULE_QUEUE_WARNING:  50
    MODULE_QUEUE_CRITICAL: 100
    MODULE_QUEUE_MAX:      200
```

### 6.5 Dead Letter Queue

Events that fail delivery after max retries go to the Dead Letter Queue (DLQ):

```
DLQ entry:
    original_event:  Event
    failure_reason:  "module_crashed" | "timeout" | "queue_full" | "no_subscriber"
    failed_at:       Timestamp
    retry_count:     3
    module_target:   "planner"

DLQ is:
    - Persisted to disk (survives restarts)
    - Reviewed by the Failure Manager every 5 minutes
    - Available for manual inspection via observability API
    - Automatically replayed when the failed module recovers
```

---

## 7. Module Runtime

### 7.1 Module Model

Every cognitive module in Buddy is managed by the kernel as a **supervised actor**:

- Each module has its own message queue (inbox)
- Each module has its own internal state (isolated from other modules)
- Modules communicate ONLY through the Event Bus (no direct references)
- The kernel supervises each module and restarts it on crash

### 7.2 Module Interface Contract

Every module implements this interface:

```
interface KernelModule:
    // Identity
    name:          string              # Unique module name
    version:       string              # Semantic version
    dependencies:  string[]            # Modules that must start before this one
    subscriptions: EventType[]         # Event types this module wants to receive

    // Lifecycle
    init(config: Config) -> Result     # Called once at startup
    start() -> Result                  # Begin processing events
    stop() -> Result                   # Graceful shutdown
    health() -> HealthStatus           # Periodic health check

    // Processing
    handle(event: Event) -> ModuleResult  # Process a single event

    // State
    checkpoint() -> Snapshot           # Serialize current state for persistence
    restore(snapshot: Snapshot)        # Restore state from snapshot

    // Metadata
    resource_requirements() -> ResourceQuota  # Declared resource needs
```

### 7.3 Module Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> Registered: Kernel discovers module

    Registered --> Starting: init() called
    Starting --> Running: start() succeeds
    Starting --> Failed: start() fails

    Running --> Degraded: health() reports issues
    Degraded --> Running: health() recovers
    Degraded --> Stopping: Multiple health failures

    Running --> Stopping: stop() called
    Running --> Crashed: Unhandled exception

    Stopping --> Stopped: Graceful shutdown complete
    Crashed --> Restarting: Supervisor restarts
    Restarting --> Starting: Re-init

    Failed --> Restarting: After backoff delay
    Stopped --> [*]

    note right of Crashed
        Max restarts: 5 within 60 seconds
        After that: mark as Failed, alert user
    end note
```

### 7.4 Module Dependency Graph

```mermaid
graph TB
    EB["Event Bus<br/>(kernel, no deps)"] --> SM["State Manager"]
    EB --> OBS["Observability"]

    SM --> MEM["Memory Service"]
    SM --> WM["World Model"]

    MEM --> ATT["Attention Model"]
    MEM --> CR["Cognitive Router"]
    WM --> ATT

    ATT --> PL["Planner"]
    ATT --> DE["Decision Engine"]
    CR --> PL
    CR --> DE

    PL --> ER["Execution Runtime"]
    DE --> ER

    MEM --> LE["Learning Engine"]
    MEM --> PE["Proactive Engine"]
    MEM --> TM["Trust Model"]

    ER --> PERS["Personality Engine"]

    style EB fill:#f59e0b,color:#000
    style SM fill:#f59e0b,color:#000
    style OBS fill:#f59e0b,color:#000
```

**Startup order:** Event Bus → State Manager → Observability → Memory → World Model → Attention → Cognitive Router → Trust → Planner → Decision Engine → Execution Runtime → Learning → Proactive → Personality

### 7.5 Supervisor Strategy

The kernel uses a supervisor tree inspired by Erlang's OTP:

```
Supervisor Strategy:
    for each module:
        max_restarts:       5
        restart_window:     60 seconds
        backoff_strategy:   exponential (1s, 2s, 4s, 8s, 16s)

    if restarts_in_window > max_restarts:
        action: MARK_FAILED
        notify: failure_manager
        effect: Module disabled. Dependent modules run in degraded mode.
        user_notification: "A system component ({module.name}) is having issues.
                            Some features may be limited."
```

---

## 8. State Manager

### 8.1 State Tiers

The kernel manages five tiers of state with different persistence and consistency guarantees:

| Tier | Scope | Persistence | Consistency | Example |
|---|---|---|---|---|
| **Ephemeral** | Single computation | None (in-memory only) | None needed | Intermediate LLM response tokens |
| **Session** | Single user session | Survives suspend/resume | Per-session serializable | Conversation history, active plan |
| **Persistent** | Cross-session | Survives restarts and crashes | Strongly consistent (WAL) | User preferences, trust scores, goals |
| **Shared** | Cross-module | In-memory + periodic flush | Eventually consistent | World model, resource counters |
| **Cached** | Optimization only | Disposable | Best-effort | Embedding cache, tool response cache |

### 8.2 Write-Ahead Log (WAL)

The kernel uses a write-ahead log for crash recovery of persistent state:

```
Every persistent state mutation follows this protocol:

    1. Write the mutation to the WAL (append-only log on disk)
    2. Apply the mutation to the in-memory state
    3. Acknowledge the mutation to the caller

On crash recovery:
    1. Load the latest snapshot from disk
    2. Replay all WAL entries after the snapshot timestamp
    3. Result: fully reconstructed state, no data loss

Snapshot frequency:
    Every 5 minutes OR every 100 WAL entries, whichever comes first

WAL entry format:
    {
        sequence:    12345,
        timestamp:   "2026-07-08T16:45:00.123Z",
        module:      "trust_model",
        operation:   "update",
        key:         "trust.code_execution",
        old_value:   0.72,
        new_value:   0.74,
        trace_id:    "trace_abc"
    }
```

### 8.3 Transactional State Changes

When a cognitive cycle produces multiple state changes, they are applied atomically:

```
function apply_state_changes(changes: StateChange[]):
    transaction = state_manager.begin_transaction()
    try:
        for change in changes:
            transaction.apply(change)
        transaction.commit()         // Writes to WAL + updates in-memory
    except ConflictError:
        transaction.rollback()       // Discard all changes
        raise                        // Let the Executive Controller handle it
```

### 8.4 State Access Patterns

```mermaid
graph LR
    subgraph "Read Path (fast)"
        R1["Module requests state"] --> R2["State Manager checks in-memory cache"]
        R2 -->|"Cache hit"| R3["Return immediately (< 1ms)"]
        R2 -->|"Cache miss"| R4["Load from persistent store"]
        R4 --> R5["Populate cache"] --> R3
    end

    subgraph "Write Path (safe)"
        W1["Module submits mutation"] --> W2["Write to WAL (fsync)"]
        W2 --> W3["Apply to in-memory state"]
        W3 --> W4["Acknowledge to module"]
        W3 --> W5["Invalidate caches of other modules"]
    end
```

---

## 9. Context Switch Engine

### 9.1 What a Context Switch Is

A context switch occurs when Buddy must temporarily abandon its current cognitive task to handle something more urgent, then later resume the original task.

### 9.2 The Context Stack

Buddy maintains a bounded context stack (max depth: 5):

```
Context Stack:
    ┌─────────────────────────────────────┐
    │ [4] (empty — max depth)             │
    ├─────────────────────────────────────┤
    │ [3] (empty)                         │
    ├─────────────────────────────────────┤
    │ [2] (empty)                         │
    ├─────────────────────────────────────┤
    │ [1] Slack DM from Raj              │
    │     saved_at: 16:45:32              │
    │     plan_step: reading message      │
    ├─────────────────────────────────────┤
    │ [0] Helping user write unit tests   │  ← Base task
    │     saved_at: 16:44:10              │
    │     plan_step: 3 of 5              │
    │     working_memory: [test file, error output] │
    └─────────────────────────────────────┘
    ACTIVE: Calendar reminder (meeting in 5 min)
```

### 9.3 Context Save/Restore Protocol

```
function save_context(current_work) -> ContextFrame:
    frame = {
        task_id:          current_work.id,
        task_description: current_work.description,
        plan:             current_work.plan,
        plan_step:        current_work.current_step,
        working_memory:   current_work.working_memory.snapshot(),
        tool_state:       current_work.pending_tool_calls,
        accumulated_output: current_work.partial_response,
        saved_at:         now(),
        interruptible:    true
    }
    context_stack.push(frame)
    return frame

function restore_context() -> ContextFrame:
    if context_stack.is_empty():
        return null  // Nothing to resume

    frame = context_stack.pop()
    elapsed = now() - frame.saved_at

    if elapsed > CONTEXT_EXPIRY:
        // Too much time has passed. Context is stale.
        discard(frame)
        return null

    // Restore working memory
    working_memory.restore(frame.working_memory)

    // Check if the world has changed since we saved
    if world_model.changed_since(frame.saved_at):
        // Re-validate the saved plan against new world state
        if plan_still_valid(frame.plan, world_model):
            return frame  // Resume from where we left off
        else:
            // Plan is invalidated. User will need to confirm.
            return invalidated(frame, reason="world_changed")

    return frame

Constants:
    CONTEXT_EXPIRY = 30 minutes  // After 30 min, saved context is too stale to resume
    MAX_STACK_DEPTH = 5          // Deeper than 5 nested interrupts → oldest context is discarded
```

### 9.4 Worked Example: Cascading Interrupts

```
16:40:00  User: "Help me refactor this function"
          → ACTIVE: Refactoring task (plan: analyze → extract → rename → test)
          → Plan step: analyzing function

16:42:15  [TOOL_COMPLETED] Analysis done. Moving to extraction.
          → Plan step: extracting helper function

16:43:00  [INTERRUPT: Slack DM from Raj: "Is the deployment ready?"]
          → Priority: BACKGROUND (not urgent enough to interrupt)
          → Action: QUEUE in attention queue. Continue refactoring.

16:43:30  [INTERRUPT: Calendar: "1:1 with Sarah in 5 minutes"]
          → Priority: INTERACTIVE (promotable — deadline approaching)
          → Action: CONTEXT SWITCH
            └── Save: {refactoring, step=extract, working_memory=[function_ast]}
            └── Context stack: [refactoring]
            └── ACTIVE: "Your 1:1 with Sarah is in 5 minutes. Want talking points?"

16:44:00  User: "Yes, what did we discuss last time?"
          → Memory retrieval for last 1:1 with Sarah
          → Response: "Last time you discussed..."

16:44:20  [INTERRUPT: Terminal: test suite finished with 2 failures]
          → Priority: BACKGROUND (not urgent enough to interrupt calendar prep)
          → Action: QUEUE. Note in world model. Continue calendar prep.

16:44:45  User: "Thanks, I'll head to the meeting now"
          → Calendar prep COMPLETE.
          → Context stack: [refactoring]
          → RESTORE: refactoring context
          → Buddy: "Picking up where we left off — I was extracting the helper function.
                     Also, your test suite just finished with 2 failures. Want me to check
                     those after the refactor?"

16:45:00  → ACTIVE: Refactoring task, step=extract (resumed)
```

---

## 10. Interrupt Controller

### 10.1 Interrupt Priority Levels

```
INTERRUPT PRIORITY TABLE:

Level 0: NON-MASKABLE (NMI)
    Cannot be deferred or ignored under any circumstances.
    Examples:
        - User explicitly speaks / sends a message
        - Kernel shutdown signal
        - Security alert (credential exposure)
        - Resource critical (out of memory, disk full)

Level 1: HIGH
    Can only be deferred by NMI.
    Examples:
        - Voice barge-in
        - Active tool failure
        - Plan step failure during execution

Level 2: STANDARD
    Can be deferred by NMI and HIGH. Can be batched.
    Examples:
        - Calendar reminder (> 5 minutes away)
        - Slack notification
        - GitHub event
        - Background task completion

Level 3: DEFERRABLE
    Can be deferred indefinitely. Processed during idle.
    Examples:
        - World model update (non-urgent)
        - Plugin health check
        - Statistics collection
        - Memory consolidation result
```

### 10.2 Interrupt Masking

During certain operations, lower-priority interrupts are masked (temporarily suppressed):

```
Mask Rules:
    During LLM generation:
        Mask: Level 3 (DEFERRABLE)
        Allow: Level 0, 1, 2

    During tool execution:
        Mask: Level 2, 3 (STANDARD + DEFERRABLE)
        Allow: Level 0, 1

    During user voice response (TTS playing):
        Mask: Level 2, 3
        Allow: Level 0 (user barge-in), Level 1

    During crash recovery:
        Mask: Level 1, 2, 3 (everything except NMI)
        Allow: Level 0 only
```

### 10.3 Interrupt Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Raised: Event triggers interrupt

    Raised --> Evaluated: Interrupt Controller checks priority
    Evaluated --> Masked: Priority below current mask level
    Evaluated --> Queued: Priority above mask, but current work not at a safe preemption point
    Evaluated --> Dispatched: Priority above mask, safe to preempt now

    Masked --> Queued: Mask lowered
    Queued --> Dispatched: Safe preemption point reached

    Dispatched --> Handling: Context saved, interrupt handler executing
    Handling --> Completed: Handler finishes
    Handling --> Escalated: Handler fails

    Completed --> Resuming: Restore previous context
    Escalated --> Resuming: Failure Manager handles, then restore

    Resuming --> [*]: Previous work resumed
```

### 10.4 Nested Interrupt Handling

```
When interrupt B arrives while handling interrupt A:

    if B.priority > A.priority:
        // B preempts A
        save_context(A)      // Push A onto context stack
        handle(B)            // Process B
        restore_context(A)   // Resume A after B completes

    if B.priority == A.priority:
        // Queue B, finish A first (FIFO within priority)
        queue(B)

    if B.priority < A.priority:
        // Mask B until A completes
        defer(B)
```

---

## 11. Background Runtime

### 11.1 Background Process Table

| Process | Cadence | Priority | Resource Budget | Description |
|---|---|---|---|---|
| **Memory Extraction** | Every 30 min (idle) | BACKGROUND | 5K tokens, 30s wall clock | Extract facts from unconsolidated episodes |
| **Memory Consolidation** | Daily 3:00 AM | IDLE | 50K tokens, 5 min wall clock | Merge, deduplicate, resolve conflicts |
| **Memory Decay** | Weekly Sunday 4:00 AM | IDLE | Minimal | Apply decay function, archive low-importance |
| **Reflection** | After each System 2 cycle | BACKGROUND | 2K tokens, 10s wall clock | Self-evaluate last interaction |
| **Weekly Reflection** | Weekly Sunday 3:00 AM | IDLE | 10K tokens, 2 min wall clock | Summarize week, identify patterns |
| **Proactive Scan** | Every 5 min (idle) | BACKGROUND | 3K tokens, 15s wall clock | Check goals, deadlines, opportunities |
| **World Model Refresh** | Every 60 seconds | BACKGROUND | Minimal (API calls) | Poll calendar, environment, devices |
| **Plugin Health** | Every 60 seconds | IDLE | Minimal | Ping all active MCP servers |
| **Kernel Heartbeat** | Every 10 seconds | IDLE | Negligible | Emit heartbeat event, check watchdog |
| **State Snapshot** | Every 5 min or 100 WAL entries | IDLE | I/O only | Persist state snapshot to disk |
| **Trust Recalculation** | After each tool call result | BACKGROUND | Negligible | Update trust scores based on success/failure |
| **Cache Warming** | On startup, then hourly | IDLE | 10K tokens | Pre-embed common queries, pre-fetch calendar |

### 11.2 Background Resource Allocation

```
Background Runtime Total Budget:
    Max concurrent background processes:  3
    Max total CPU share:                  30% of available
    Max total token budget per hour:      100K tokens
    Max total wall clock per hour:        15 minutes

When foreground work is active:
    Background processes YIELD immediately.
    Resume when foreground work completes.

When system is idle (no user interaction for > 2 minutes):
    Background processes run at full allocated budget.

When system is under resource pressure:
    Background processes are suspended entirely.
    Only kernel heartbeat and plugin health continue.
```

### 11.3 Background Scheduling

```mermaid
graph TB
    TIMER["Timer Event<br/>(periodic tick)"] --> BGS["Background<br/>Scheduler"]

    BGS --> CHECK{"System<br/>idle?"}
    CHECK -->|Yes| RUN["Run next<br/>scheduled job"]
    CHECK -->|No| DEFER["Defer to<br/>next idle period"]

    RUN --> BUDGET{"Within<br/>resource<br/>budget?"}
    BUDGET -->|Yes| EXECUTE["Execute<br/>background job"]
    BUDGET -->|No| THROTTLE["Throttle:<br/>wait for next<br/>budget window"]

    EXECUTE --> PREEMPT{"Foreground<br/>event?"}
    PREEMPT -->|Yes| YIELD["Yield immediately<br/>Save checkpoint"]
    PREEMPT -->|No| COMPLETE["Complete job<br/>Emit result event"]
```

---

## 12. Execution Runtime

### 12.1 Plan Execution Engine

The Execution Runtime is responsible for running plans produced by the Planner cognitive module. It handles the mechanics of execution: sequencing, parallelism, checkpointing, retries, and cancellation.

```mermaid
sequenceDiagram
    participant PL as Planner
    participant ER as Execution Runtime
    participant MCP as MCP Host
    participant SM as State Manager
    participant IC as Interrupt Controller

    PL->>ER: execute(plan)
    ER->>SM: checkpoint(plan, step=0)

    loop For each step in plan
        ER->>IC: Check for pending interrupts
        alt Interrupt pending
            IC-->>ER: Preempt
            ER->>SM: checkpoint(plan, current_step)
            Note over ER: Context switch occurs
        end

        ER->>MCP: tool_call(step.tool, step.args)

        alt Success
            MCP-->>ER: result
            ER->>SM: checkpoint(plan, next_step)
            ER->>ER: Evaluate result against expectations
        else Failure
            MCP-->>ER: error
            ER->>ER: Apply retry policy
            alt Retries remaining
                ER->>MCP: Retry tool_call
            else Max retries exceeded
                ER->>PL: Request replan from current state
            end
        end
    end

    ER->>PL: Plan execution complete
```

### 12.2 Retry Policies

```
RetryPolicy:
    strategy:       EXPONENTIAL_BACKOFF
    initial_delay:  500ms
    max_delay:      30s
    multiplier:     2.0
    max_retries:    3
    jitter:         ±20%

CircuitBreaker (per tool):
    failure_threshold:    3 failures in 60 seconds
    open_duration:        120 seconds
    half_open_max_calls:  1

    States:
        CLOSED  → Normal operation. Failures counted.
        OPEN    → All calls immediately fail. Timer running.
        HALF_OPEN → Single test call allowed. If success → CLOSED. If fail → OPEN.
```

### 12.3 Cancellation Protocol

```
function cancel_plan(plan, reason):
    1. Set plan.status = CANCELLING
    2. If a tool call is in-flight:
        a. If tool supports cancellation: send cancel signal
        b. If tool does not: wait for completion (bounded by deadline)
        c. Discard the result
    3. Evaluate compensation actions:
        for each completed_step in plan.completed_steps (reverse order):
            if completed_step.has_compensation:
                execute(completed_step.compensation_action)
                // e.g., If step created a file, compensation deletes it
    4. Set plan.status = CANCELLED
    5. Emit event: COGNITIVE.plan_cancelled
    6. Release resources allocated to this plan
```

### 12.4 Checkpointing

Every plan step is checkpointed before and after execution:

```
Checkpoint:
    plan_id:            "plan_abc123"
    step_index:         3
    step_status:        "completed"
    accumulated_results: [result_step_0, result_step_1, result_step_2, result_step_3]
    remaining_steps:    [step_4, step_5]
    partial_response:   "I've created the file and added the function..."
    timestamp:          "2026-07-08T16:45:30Z"

On crash recovery:
    Load latest checkpoint for each active plan.
    Resume from checkpoint.step_index + 1.
    Use accumulated_results as context for remaining steps.
```

---

## 13. Resource Manager

### 13.1 Managed Resources

| Resource | Unit | Tracking Granularity | Enforcement |
|---|---|---|---|
| **CPU** | Percentage | Per-module, per-priority-level | Soft limit via time-slicing |
| **GPU** | Percentage | Global (shared by Ollama, Whisper, embeddings) | Queue-based allocation |
| **Tokens** | Count | Per-cycle, per-hour, per-day | Hard limit — exceeded = yield |
| **API Budget** | Cost ($) | Per-provider, per-day, per-month | Hard limit — exceeded = switch to local |
| **Working Memory** | Bytes | Per-module | Eviction policy (LRU) |
| **Attention Budget** | Tokens | Per-cycle | Hard limit via Context Assembly |

### 13.2 Token Budget Management

```
TokenBudget:
    per_cycle:
        max:        200K tokens
        warning:    150K tokens
        allocated:  { planner: 50K, llm_calls: 100K, memory: 30K, tools: 20K }

    per_hour:
        max:        2M tokens (cloud) / unlimited (local)
        warning:    1.5M tokens

    per_day:
        max:        20M tokens (cloud) / unlimited (local)
        warning:    15M tokens

    on_warning:
        - Observability alert
        - Switch to cheaper models for non-critical tasks
        - Increase local model usage

    on_exceeded:
        - Block new cloud LLM calls
        - Route ALL requests to local model
        - Inform user: "I've hit my daily token limit for cloud models.
                         I'm running on local models now — responses may be
                         slower or less detailed."
```

### 13.3 API Budget Management

```
function check_api_budget(provider, estimated_cost):
    remaining = budget.daily[provider] - budget.spent_today[provider]

    if estimated_cost > remaining:
        // Try alternative
        alternative = find_cheaper_alternative(provider)
        if alternative:
            return alternative
        // No alternative: switch to local
        if local_model.available:
            return local_model
        // No local: inform user
        return BUDGET_EXCEEDED_ERROR

    budget.spent_today[provider] += estimated_cost
    return APPROVED
```

### 13.4 Resource Reclamation

When resource pressure is detected:

```
Reclamation Cascade (executed in order until pressure relieved):

    Level 1: SOFT RECLAIM
        - Flush caches (embedding cache, tool response cache)
        - Reduce background process frequency by 50%
        - Shrink module queue limits

    Level 2: MODERATE RECLAIM
        - Suspend all IDLE-priority background processes
        - Reduce attention budget by 30% (less context per interaction)
        - Switch to smaller/cheaper models

    Level 3: AGGRESSIVE RECLAIM
        - Suspend all BACKGROUND-priority processes
        - Kill non-essential modules (proactive engine, learning engine)
        - Reduce to essential-only operation (conversation, basic memory, tools)

    Level 4: EMERGENCY
        - Serialize all state to disk
        - Notify user: "I'm running low on resources.
                         Some features are temporarily disabled."
        - Operate in minimal mode until resources recover
```

---

## 14. Observability Model

### 14.1 Three Pillars

```mermaid
graph TB
    subgraph "Observability"
        M["📊 METRICS<br/>Counters, gauges, histograms<br/>System health at a glance"]
        L["📝 LOGS<br/>Structured events<br/>What happened and when"]
        T["🔗 TRACES<br/>Distributed traces<br/>How events flow through modules"]
    end
```

### 14.2 Key Metrics

| Metric | Type | Description |
|---|---|---|
| `kernel.uptime` | Gauge | Seconds since last boot |
| `kernel.events_processed` | Counter | Total events processed (by type, by priority) |
| `kernel.events_dropped` | Counter | Events dropped due to backpressure |
| `scheduler.queue_depth` | Gauge | Current queue depth per priority level |
| `scheduler.wait_time_ms` | Histogram | Time events wait before processing |
| `module.{name}.status` | Gauge | Current lifecycle state (0=stopped, 1=running, 2=degraded) |
| `module.{name}.process_time_ms` | Histogram | Time to process each event |
| `module.{name}.error_count` | Counter | Errors per module |
| `execution.plan_duration_ms` | Histogram | Total plan execution time |
| `execution.tool_call_duration_ms` | Histogram | Per-tool-call duration |
| `execution.retries` | Counter | Retry count (by tool, by error type) |
| `resources.tokens_used` | Counter | Tokens consumed (by provider, by module) |
| `resources.api_cost_cents` | Counter | API cost in cents (by provider) |
| `memory.reads` | Counter | Memory reads (by memory type) |
| `memory.writes` | Counter | Memory writes (by memory type) |
| `context_switches` | Counter | Number of context switches |
| `interrupts` | Counter | Interrupts handled (by level) |

### 14.3 Structured Logging

Every log entry includes:

```json
{
  "timestamp": "2026-07-08T16:45:00.123Z",
  "level": "INFO",
  "module": "planner",
  "trace_id": "trace_abc123",
  "span_id": "span_def456",
  "event": "plan_step_completed",
  "message": "Step 3 of 5 completed: tool_call(github.list_prs)",
  "data": {
    "plan_id": "plan_xyz",
    "step_index": 3,
    "duration_ms": 342,
    "tool": "github.list_prs",
    "result_size": 5
  }
}
```

### 14.4 Distributed Tracing

A single user interaction generates a trace that spans multiple modules:

```
Trace: trace_abc123
├── Span: cognitive_router (2ms)
│   └── Decision: DELIBERATE_PATH
├── Span: attention_model (15ms)
│   └── Context budget allocated
├── Span: context_assembly (48ms)
│   ├── Span: semantic_memory_search (12ms)
│   ├── Span: episodic_memory_search (18ms)
│   ├── Span: graph_traversal (15ms)
│   └── Span: compression (3ms)
├── Span: planner (320ms)
│   └── Plan: 3 steps generated
├── Span: execution_runtime (1850ms)
│   ├── Span: tool_call(github.list_prs) (342ms)
│   ├── Span: tool_call(github.get_pr_details) (520ms)
│   └── Span: llm_call(synthesize_response) (988ms)
├── Span: personality_engine (5ms)
│   └── Applied: warmth=0.65, verbosity=0.45
├── Span: memory_write (8ms)
│   └── Episodic memory appended
└── Total: 2248ms
```

### 14.5 Decision Audit Trail

The kernel maintains a queryable decision audit trail:

```
Every decision by the Executive Controller is recorded:

    decision_log:
        timestamp:    "2026-07-08T16:45:00.123Z"
        trace_id:     "trace_abc123"
        decision:     "preempt_background_for_user_input"
        reason:       "USER_INPUT.text_message has priority CRITICAL, current work is BACKGROUND"
        preempted:    "memory_consolidation"
        context:      { preempted_progress: "45%", will_resume: true }

This log enables:
    - Post-hoc debugging: "Why did Buddy ignore my Slack message for 30 seconds?"
    - Trust audit: "What did Buddy do autonomously this week?"
    - Performance analysis: "Where is Buddy spending the most time?"
```

---

## 15. Plugin Runtime

### 15.1 Plugin Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Discovered: Plugin found in registry or filesystem

    Discovered --> Installing: User approves / auto-install
    Installing --> Installed: Dependencies resolved, binary verified

    Installed --> Configuring: Credentials and permissions set
    Configuring --> Ready: Configuration valid

    Ready --> Starting: Kernel activates plugin
    Starting --> Running: MCP handshake successful
    Starting --> Failed: Handshake failed / health check failed

    Running --> Degraded: Intermittent errors
    Degraded --> Running: Errors resolved
    Degraded --> Crashed: Sustained failures

    Running --> Updating: New version available
    Updating --> Running: Hot reload successful
    Updating --> Crashed: Hot reload failed

    Crashed --> Restarting: Auto-restart (within limit)
    Restarting --> Starting: Re-init

    Running --> Stopping: User disables / kernel shutdown
    Stopping --> Stopped: Graceful shutdown

    Failed --> [*]: User uninstalls or investigates
    Stopped --> [*]

    note right of Crashed
        Circuit breaker opens
        after 3 crashes in 60s
    end note
```

### 15.2 Plugin Sandbox Enforcement

```
Every plugin runs under these runtime constraints:

Resource Limits:
    max_memory:          256 MB (configurable per plugin)
    max_cpu_time:        5s per tool call
    max_concurrent_calls: 3
    max_file_descriptors: 64
    max_network_connections: 10

Network Isolation:
    allowed_hosts:       Only domains declared in plugin manifest
    blocked_hosts:       ["*.internal", "localhost", "metadata.google.internal"]
    protocol:            HTTPS only (unless explicitly declared)

Filesystem Isolation:
    readable_paths:      Only paths declared in manifest
    writable_paths:      Only paths declared in manifest
    blocked_paths:       ["/etc", "/var", "~/.ssh", "~/.gnupg", WAL directory]

Enforcement:
    stdio transport:     Process resource limits (ulimit / cgroups)
    docker transport:    Container resource limits + network policies
    http transport:      Firewall rules + request rate limiting
```

### 15.3 Plugin Health Contract

Every plugin must respond to health checks:

```
Health Check Protocol:
    Frequency:           Every 60 seconds
    Timeout:             5 seconds
    Method:              MCP ping or HTTP GET /health

    Healthy response:    { status: "ok", latency_ms: 23 }
    Degraded response:   { status: "degraded", reason: "rate_limited" }
    No response:         Timeout → mark as UNHEALTHY

    Consequences:
        3 consecutive UNHEALTHY → Restart plugin
        5 restarts in 5 minutes → Circuit breaker OPEN
        Circuit breaker OPEN    → Plugin disabled, user notified
```

### 15.4 Hot Reload

Plugins can be updated without restarting the kernel:

```
function hot_reload(plugin, new_version):
    1. Download and verify new version (signature check)
    2. Start new instance in parallel (new_instance)
    3. Health check new_instance
    4. If healthy:
        a. Drain old instance (stop sending new tool calls)
        b. Wait for in-flight calls to complete (max 10 seconds)
        c. Swap routing: all new calls → new_instance
        d. Stop old instance
        e. Log: "Plugin {plugin.name} updated: {old_version} → {new_version}"
    5. If unhealthy:
        a. Kill new_instance
        b. Keep old instance running
        c. Log: "Plugin {plugin.name} hot reload failed. Keeping v{old_version}."
```

---

## 16. Failure Model

### 16.1 Failure Severity Classification

| Severity | Description | Example | Kernel Response |
|---|---|---|---|
| **S0: Cosmetic** | No functional impact | Log formatting error, metric miscalculation | Log and continue |
| **S1: Degraded** | Feature works with reduced quality | Cloud LLM slow → higher latency responses | Switch to fallback, alert observability |
| **S2: Partial Outage** | One module/capability offline | Memory service crashed, voice pipeline down | Restart module, disable dependent features, notify user |
| **S3: Major Outage** | Multiple modules offline, core loop impaired | Database unreachable, network down | Enter minimal mode, preserve state, notify user urgently |
| **S4: Catastrophic** | Kernel itself is compromised | State corruption, OOM, disk full | Emergency serialize, notify user, safe shutdown |

### 16.2 Per-Module Circuit Breakers

```mermaid
stateDiagram-v2
    [*] --> Closed: Normal operation

    Closed --> Open: failure_count >= threshold (3)
    Open --> HalfOpen: After cooldown (120s)
    HalfOpen --> Closed: Test call succeeds
    HalfOpen --> Open: Test call fails

    note right of Open
        All calls immediately return
        cached/default response.
        Module restart attempted.
    end note
```

### 16.3 Graceful Degradation Matrix

| Component Down | Still Works | Doesn't Work | User Experience |
|---|---|---|---|
| **Cloud LLM** | Text chat (local model), tools, memory | High-quality reasoning, complex planning | "Running on local model. Responses may be simpler." |
| **Local model (Ollama)** | Cloud LLM, tools, memory, voice | Local-only operation, offline mode | "Local model unavailable. Using cloud." |
| **Memory Service** | Conversation (no history), tools | Memory retrieval, learning, consolidation | "Memory is temporarily offline. I may ask things I should know." |
| **Knowledge Graph** | Everything except relationship context | Entity/relationship queries, social context | "Working without my relationship data." |
| **Voice Pipeline** | Text chat, tools, memory | Voice input/output | "Voice is offline. Let's use text." |
| **Event Bus** | Nothing (kernel degrades to direct calls) | Event-driven architecture, async processing | Direct synchronous fallback. Slower but functional. |
| **Database** | Cached data, in-memory state | Persistence, long-term memory, new writes | "Read-only mode. I can't save new information right now." |
| **All Network** | Local models, local tools, cached memory | Cloud LLM, external tools (GitHub, Slack, etc.) | "Offline mode. Limited to local capabilities." |

### 16.4 Watchdog Timer

```
The kernel runs a watchdog timer:

    Interval:           10 seconds
    Check:              Is the executive loop still processing events?
    Mechanism:          Background thread increments a counter.
                        Executive loop resets the counter on each cycle.

    If counter exceeds threshold (3 missed resets = 30 seconds):
        1. Log CRITICAL: "Executive loop appears hung"
        2. Capture stack trace of all threads
        3. Force-kill any module that has been processing for > 60 seconds
        4. Restart the executive loop
        5. Emit KERNEL.watchdog_triggered event

    This is the LAST LINE OF DEFENSE against the kernel itself hanging.
```

### 16.5 Cascade Failure Prevention

```
Rules:
    1. No module restart triggers another module restart
        (restart events are not propagated as CRITICAL)

    2. Module restarts are rate-limited per module
        (max 5 per 60 seconds, then circuit breaker opens)

    3. A module in FAILED state does not cause dependent modules to fail
        (dependent modules enter DEGRADED state instead)

    4. The kernel NEVER restarts itself automatically
        (only a human or external process supervisor can restart the kernel)

    5. Resource reclamation never starves the kernel's own event processing
        (kernel reserves 10% of all resources for its own operation)
```

---

## 17. Testing Strategy

### 17.1 Deterministic Replay Engine

Because the kernel follows principle **K2 (Deterministic Replay)**, any sequence of events can be replayed to reproduce behavior:

```
Recording:
    During normal operation, the kernel records:
        - All incoming events (with timestamps)
        - All LLM responses (cached as fixtures)
        - All tool results (cached as fixtures)
        - All state snapshots (periodic)

Replaying:
    Given a recording:
        1. Initialize kernel with the recording's initial state snapshot
        2. Feed events in recorded order
        3. Substitute LLM calls with cached responses
        4. Substitute tool calls with cached results
        5. Assert: Module invocations match recorded sequence
        6. Assert: State snapshots match at each checkpoint

Use Cases:
    - Bug reproduction: "Replay the session where Buddy sent the wrong email"
    - Regression testing: "Does the new planner produce the same plan for this input?"
    - Performance analysis: "How long did each module take during this interaction?"
```

### 17.2 Synthetic User Simulation

```
The testing framework includes a synthetic user that can:

    - Send text messages at configured intervals
    - Simulate voice input (pre-recorded audio)
    - Trigger external events (calendar changes, Slack messages, GitHub webhooks)
    - Respond to Buddy's questions (scripted responses)
    - Simulate interruptions and barge-in
    - Simulate long sessions (hours, days of compressed time)

Test Scenarios:
    Scenario: "Monday Morning"
        1. Boot kernel (cold start)
        2. User logs in at 9:00 AM
        3. Buddy delivers morning briefing
        4. User asks about calendar
        5. Calendar event arrives (meeting in 15 min)
        6. User starts coding
        7. Slack message arrives
        8. User voice-asks about the Slack message
        9. User asks Buddy to respond to the Slack
        10. Verify: All context switches happened correctly
                    All priorities were respected
                    No events were dropped
                    Proactive briefing was delivered once
```

### 17.3 Chaos Testing

```
Chaos Tests inject failures during normal operation:

    chaos.kill_module("memory_service", after=random(5s, 30s))
    chaos.network_partition(duration=random(10s, 60s))
    chaos.slow_llm_response(delay=random(5s, 30s))
    chaos.corrupt_state("working_memory", field="active_plan")
    chaos.fill_disk(percentage=95)
    chaos.exhaust_token_budget()
    chaos.concurrent_interrupts(count=10, within=1s)

Assertions:
    - Kernel never fully stops
    - User always receives SOME response (even if degraded)
    - No state corruption after recovery
    - Observability captured the failure and recovery
    - Degraded features are correctly identified and communicated
```

### 17.4 Time-Travel Debugging

```
Using the WAL and event log:

    time_travel.goto(timestamp="2026-07-08T16:43:00Z")

    Result:
        - Kernel state reconstructed to that exact moment
        - All internal state registers visible
        - Event queue contents visible
        - Active plans and their progress visible
        - Module states visible

    time_travel.step_forward()
        - Process the next event
        - Show state changes

    time_travel.step_forward(n=10)
        - Process 10 events
        - Show cumulative state changes

This enables:
    - "Why did Buddy make this decision at 16:43?"
    - "What was the state of working memory when the error occurred?"
    - "What events were in the queue when the interrupt fired?"
```

### 17.5 Cognitive Performance Benchmarks

```
Benchmark Suite:

    BENCH-01: Cold Boot Time
        Target: < 5 seconds to READY state
        Measure: Time from process start to first event accepted

    BENCH-02: First Token Latency (simple query)
        Target: < 500ms
        Measure: Time from user input to first response token

    BENCH-03: First Token Latency (complex query)
        Target: < 2000ms
        Measure: Time from user input to first response token (with planning)

    BENCH-04: Context Switch Latency
        Target: < 50ms
        Measure: Time to save current context and begin processing interrupt

    BENCH-05: Voice Barge-In Latency
        Target: < 200ms
        Measure: Time from user speech detected to TTS cancelled

    BENCH-06: Memory Retrieval
        Target: < 100ms
        Measure: Time for full context assembly (all memory types)

    BENCH-07: Plan Execution (3-step)
        Target: < 5s
        Measure: Time to execute a 3-step sequential plan

    BENCH-08: Crash Recovery
        Target: < 10s
        Measure: Time from crash to READY state with restored state

    BENCH-09: 1000 Events/Second Sustained
        Target: No dropped events, queue depth stable
        Measure: 60 seconds of 1000 events/second

    BENCH-10: 24-Hour Stability
        Target: No memory leaks, no crashes, stable performance
        Measure: Continuous operation with synthetic user for 24 hours
```

---

## 18. Future Evolution

### 18.1 Year 1: Stabilization

```
Focus: Make the kernel rock-solid for single-user, single-device operation.

    - All 16 subsystems implemented and tested
    - Chaos testing passes all scenarios
    - 24-hour stability benchmark passes consistently
    - Deterministic replay works for all module types
    - Performance benchmarks met on recommended hardware
    - WAL-based crash recovery proven reliable
```

### 18.2 Year 2-3: Extensibility

```
Focus: Make it easy to add new cognitive modules without kernel changes.

    - Module SDK published: Any developer can create a cognitive module
    - Module hot-swap: Replace a module at runtime without kernel restart
    - Module versioning: Run multiple versions of a module, A/B test
    - Custom event types: Modules can define new event types
    - Custom resource types: Modules can declare new managed resources
```

### 18.3 Year 5: Distribution

```
Focus: Multi-device, multi-instance kernel.

    - Distributed event bus: Events can flow between kernel instances
    - State synchronization: State Manager syncs across devices
    - Federated modules: Some modules run on device, some in cloud
    - Split-brain resolution: Handle conflicting state from offline devices
    - Leader election: Which device is the "primary" Buddy?
```

### 18.4 Year 10: Cognitive Module Marketplace

```
Focus: Ecosystem of third-party cognitive modules.

    - Signed, verified cognitive modules
    - Module sandboxing (cognitive module isolation)
    - Revenue sharing for module developers
    - Module compatibility matrix
    - Standardized cognitive interfaces (beyond MCP — for reasoning, not just tools)
```

### 18.5 Kernel Extension Points

The kernel is designed to evolve without redesign via these extension points:

| Extension Point | What Can Be Added | How |
|---|---|---|
| **Event Types** | New event categories and types | Register in Event Bus taxonomy |
| **Scheduler Policies** | New scheduling algorithms | Implement `SchedulerPolicy` interface |
| **Module Types** | New cognitive modules | Implement `KernelModule` interface |
| **State Tiers** | New state persistence strategies | Implement `StateBackend` interface |
| **Resource Types** | New managed resources (e.g., GPU memory, bandwidth) | Register in Resource Manager |
| **Failure Strategies** | New failure recovery patterns | Implement `FailureStrategy` interface |
| **Observability Exporters** | New metric/log/trace destinations | Implement `ObservabilityExporter` interface |
| **Plugin Transports** | New ways to communicate with plugins (e.g., WASM) | Implement `PluginTransport` interface |

---

## Appendix A: Kernel Interface Summary

```
KernelAPI:
    // Lifecycle
    boot(config: KernelConfig) -> BootResult
    shutdown(reason: string) -> void
    suspend() -> SuspendToken
    resume(token: SuspendToken) -> void

    // Event Bus
    publish(event: Event) -> void
    subscribe(module: string, event_types: EventType[]) -> Subscription
    unsubscribe(subscription: Subscription) -> void

    // State
    get_state(key: string) -> any
    set_state(key: string, value: any) -> void
    transaction(mutations: StateMutation[]) -> TransactionResult

    // Scheduling
    schedule(work: WorkItem, priority: Priority) -> WorkHandle
    cancel(handle: WorkHandle) -> void
    deadline(handle: WorkHandle, deadline: Timestamp) -> void

    // Resources
    request_budget(resource: ResourceType, amount: number) -> BudgetGrant
    release_budget(grant: BudgetGrant) -> void
    query_budget(resource: ResourceType) -> BudgetStatus

    // Modules
    register_module(module: KernelModule) -> void
    start_module(name: string) -> void
    stop_module(name: string) -> void
    module_status(name: string) -> ModuleStatus

    // Observability
    query_metrics(filter: MetricFilter) -> Metric[]
    query_logs(filter: LogFilter) -> LogEntry[]
    query_traces(trace_id: string) -> Trace
    query_decisions(filter: DecisionFilter) -> Decision[]

    // Plugins
    install_plugin(manifest: PluginManifest) -> void
    uninstall_plugin(name: string) -> void
    plugin_status(name: string) -> PluginStatus

    // Testing
    record_session() -> Recording
    replay_session(recording: Recording) -> ReplayResult
    time_travel(timestamp: Timestamp) -> KernelSnapshot
```

---

## Appendix B: Design Decisions Register

| Decision | Chosen | Rejected | Reasoning |
|---|---|---|---|
| **Scheduling model** | Multi-Level Priority Queue | Pure event loop, Actor model, Task graph | Need priority differentiation + preemption + background fairness. Event loop has no priorities. Actor model has per-actor queues that can't be centrally prioritized. |
| **Module communication** | Event Bus (pub/sub) | Direct method calls, Shared memory, RPC | Isolation (K6) requires no direct references. Pub/sub enables subscription, replay, and observability. |
| **State persistence** | Write-Ahead Log + Snapshots | Database-first, Pure in-memory, Event sourcing | WAL gives crash recovery with minimal I/O. Snapshots prevent unbounded WAL growth. Full event sourcing would be too expensive for every state change. |
| **Failure handling** | Circuit breaker + Supervisor tree | Global error handler, Let-it-crash (pure), Retry-everything | Circuit breakers prevent cascade. Supervisors restart modules automatically. Global handler would be a God Object. Pure let-it-crash lacks resource protection. |
| **Context switch model** | Bounded stack (depth 5) | Unbounded stack, Queue-based, No context switching | Unbounded risks memory exhaustion. Queue-based loses LIFO locality (you want to resume the MOST RECENT interrupted task). Depth 5 is sufficient for real-world interrupt nesting. |
| **Plugin isolation** | Process-level (stdio) + Container (docker) | In-process, Thread-level, WASM | Process isolation is sufficient for trusted plugins and easy to implement. Containers for untrusted. WASM ecosystem not mature enough yet. In-process has zero isolation. |
| **Observability** | Built into kernel (every event traced) | Opt-in per module, External APM only | Principle K5 (Observable by Default). External-only misses internal kernel events. Opt-in means bugs in unobserved modules are invisible. |
| **Background scheduling** | Yield-on-foreground + resource budget | Fixed time slices, Priority inversion, Separate process | Yielding ensures user never waits for background work. Budget prevents runaway background consumption. Separate process adds IPC overhead. |

---

*This Kernel Specification defines how Buddy's cognitive architecture is executed at runtime. It is the contract between the intelligence layer and the machine. It guarantees that cognitive modules run reliably, fairly, observably, and recoverably — regardless of what those modules decide to think about.*

*The kernel does not think. It ensures that thinking can happen.*
