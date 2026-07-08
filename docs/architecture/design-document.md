# Buddy — Architecture Design Document
## A Personal AI Operating System

**Version:** 1.0 — Architecture Review & Recommended Design  
**Date:** July 2026  
**Status:** Awaiting User Approval

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Architecture Review of the Existing Proposal](#2-architecture-review-of-the-existing-proposal)
3. [Critical Weaknesses](#3-critical-weaknesses)
4. [Alternative Designs Considered](#4-alternative-designs-considered)
5. [Recommended Final Architecture](#5-recommended-final-architecture)
6. [Component Diagrams](#6-component-diagrams)
7. [Sequence Diagrams](#7-sequence-diagrams)
8. [Database Design](#8-database-design)
9. [Service Responsibilities](#9-service-responsibilities)
10. [Agent Architecture](#10-agent-architecture)
11. [Memory Architecture](#11-memory-architecture)
12. [Plugin Architecture](#12-plugin-architecture)
13. [Security Model](#13-security-model)
14. [Performance Model](#14-performance-model)
15. [Deployment Architecture](#15-deployment-architecture)
16. [Technology Decision Matrix](#16-technology-decision-matrix)
17. [Risks](#17-risks)
18. [Future Evolution](#18-future-evolution)
19. [Roadmap](#19-roadmap)
20. [Final Recommendations](#20-final-recommendations)

---

## 1. Executive Summary

This document presents a **fundamentally redesigned architecture** for Buddy — not as a chatbot, voice assistant, or automation platform — but as a **persistent AI operating system** that acts as a user's digital cognitive partner.

### The Core Thesis

> Every existing AI assistant fails because it is **stateless, reactive, and siloed**. Buddy succeeds by being **stateful, proactive, and unified**.

The architecture is built on five pillars:

| Pillar | Principle | Anti-Pattern |
|---|---|---|
| **Cortex** | A cognitive core that plans, reasons, and reflects | Giant prompts with no planning |
| **Memory** | Temporal knowledge graph + tiered memory hierarchy | Context window stuffing |
| **Nervous System** | Event-driven message bus connecting all subsystems | REST polling between monoliths |
| **Skills** | MCP-native plugin protocol for all integrations | Hardcoded feature modules |
| **Surfaces** | Multi-modal interfaces (voice, desktop, mobile, web) | Single chat window |

### Key Architectural Decisions

1. **Python for the cognitive core** — Best AI/ML ecosystem, largest contributor pool for open-source
2. **Rust for performance-critical paths** — Voice pipeline, desktop shell (Tauri), proxy layer
3. **MCP as the universal tool protocol** — Industry standard, 10K+ existing servers, vendor-neutral
4. **Graphiti + PostgreSQL for memory** — Temporal knowledge graph over flat vector stores
5. **LiveKit for real-time voice** — WebRTC-native, open-source, production-grade
6. **Tauri over Electron** — 10x lighter, Rust-backed security, system webview
7. **NATS JetStream over Kafka** — Single binary, cloud-native, sufficient throughput for personal use
8. **Inngest over Temporal** — Serverless-native, lower operational burden, ideal for AI workflows
9. **Home Assistant as the smart-home integration layer** — Don't rebuild 2000+ device integrations
10. **Browser Use + Playwright for browser automation** — Don't rebuild the browser agent

---

## 2. Architecture Review of the Existing Proposal

The provided research report proposes a system built on Spring Boot, Node.js, Electron, PostgreSQL with pgvector, and custom implementations for voice, memory, and smart-home integration. Below is a critical review.

### What the Existing Proposal Gets Right

| Decision | Assessment |
|---|---|
| PostgreSQL as primary datastore | ✅ Correct. Mature, extensible, pgvector support |
| WebRTC for voice | ✅ Correct. UDP-based, low latency, industry standard |
| LiveKit for media infrastructure | ✅ Correct. Best open-source WebRTC framework |
| Human approval for high-risk actions | ✅ Correct. Essential for safety |
| Local-first when practical | ✅ Correct. Privacy by design |
| Extensibility as a core principle | ✅ Correct. Plugin systems over monoliths |

### What the Existing Proposal Gets Wrong

| Decision | Problem | Recommendation |
|---|---|---|
| **Spring Boot for backend** | JVM memory overhead (200-500MB idle), slow cold starts (5-15s), wrong ecosystem for AI | Replace with **Python (FastAPI)** for cognitive core |
| **Node.js as second backend** | Two backend runtimes = double the complexity, no clear boundary | Consolidate to Python. Use Node only where needed (Tauri frontend) |
| **Electron for desktop** | ~200MB bundle, ~400MB RAM idle, bundled Chromium | Replace with **Tauri v2** (3-10MB, ~50MB RAM, system webview) |
| **Custom smart-home implementation** | Re-inventing Home Assistant's 2000+ integrations | Integrate **Home Assistant** via its REST/WebSocket API |
| **pgvector as sole memory backend** | Flat vector search lacks temporal reasoning, relationship modeling | Add **Graphiti** temporal knowledge graph |
| **Custom voice pipeline from scratch** | Months of engineering for turn-taking, barge-in, VAD | Use **LiveKit Agents SDK** which solves this |
| **No agent framework** | The report doesn't specify how agents are orchestrated | Design custom orchestration over **LangGraph primitives** |
| **Kafka for event bus** | Massive operational overhead for a personal system | Replace with **NATS JetStream** |
| **Kubernetes as default deployment** | Wildly over-engineered for personal use | Default to **Docker Compose**, K8s as optional |

---

## 3. Critical Weaknesses

### 3.1 No Cognitive Architecture

> [!CAUTION]
> The existing proposal describes *what* the system should do but not *how it thinks*. There is no planner, no reasoner, no reflection loop, no goal manager, no world model. Without a cognitive architecture, Buddy is just a chatbot with extra tools.

### 3.2 Memory as an Afterthought

The proposal treats memory as "store conversations in PostgreSQL with pgvector." This is insufficient. A true AI OS needs:
- Temporal awareness (facts change over time)
- Memory consolidation (background processing during idle)
- Importance scoring (not all memories are equal)
- Relationship modeling (how entities connect)
- Forgetting strategy (memory decay)

### 3.3 Two-Runtime Backend

Running both Spring Boot (JVM) and Node.js doubles operational complexity, doubles the skills contributors need, and creates unclear service boundaries. For an open-source project, this kills contribution velocity.

### 3.4 No Plugin Standard

The report mentions extensibility but doesn't specify a plugin protocol. Without MCP or equivalent, every integration is custom-built.

### 3.5 No Offline Strategy

"Local-first" is mentioned as a principle but there's no concrete design for model routing between local (Ollama) and cloud (OpenAI/Anthropic/Google) providers, no graceful degradation, no sync strategy.

### 3.6 No Multi-Device Story

The proposal is desktop-centric. There's no architecture for mobile companion, cross-device memory sync, or session continuity.

---

## 4. Alternative Designs Considered

### 4.1 Full Letta-Based Architecture

**Concept:** Use Letta (MemGPT) as the entire cognitive core, leveraging its built-in memory management, agent framework, and MCP integration.

| Pro | Con |
|---|---|
| Proven memory architecture | Opinionated — hard to customize deeply |
| Sleep-time compute built-in | Tight coupling to Letta's abstractions |
| Active development | Smaller community than LangGraph |
| MCP-native | Less flexibility for custom orchestration |

**Verdict:** Integrate Letta's *memory concepts* (tiered hierarchy, sleep-time compute, self-editing memory) but build the cognitive core as a custom layer. This gives us Letta's best ideas without vendor lock-in.

### 4.2 LangGraph as Sole Orchestrator

**Concept:** Use LangGraph for all agent orchestration, state management, and workflow execution.

| Pro | Con |
|---|---|
| Production-grade state machines | Tightly coupled to LangChain ecosystem |
| Human-in-the-loop built-in | Abstractions add latency |
| Checkpointing and replay | Opinionated graph model |
| Large community | Python-only |

**Verdict:** Use LangGraph's *state machine patterns* for complex workflows, but don't make it the sole orchestration layer. Use it where graph-based orchestration is genuinely needed (multi-step planning, approval workflows).

### 4.3 Monolithic Python Application

**Concept:** Single FastAPI application with all services in one process.

| Pro | Con |
|---|---|
| Simplest deployment | No isolation between subsystems |
| Easiest development | Can't scale components independently |
| Lowest latency (in-process) | Single point of failure |
| Best for MVP | Won't work at v3+ scale |

**Verdict:** Start here for MVP. Evolve to service-oriented architecture as complexity demands.

### 4.4 Full Microservices from Day 1

**Concept:** Every component (memory, voice, planning, execution) as a separate service from the start.

| Pro | Con |
|---|---|
| Perfect isolation | Massive over-engineering for v1 |
| Independent scaling | Network latency between everything |
| Clear boundaries | Distributed debugging nightmare |
| Team parallelism | Solo developer / small team can't manage |

**Verdict:** Premature optimization. Start monolithic, extract services when pain points emerge.

---

## 5. Recommended Final Architecture

### The "Modular Monolith → Extractable Services" Approach

Start as a well-structured modular monolith in Python. Each module has strict boundaries, communicates via an internal event bus (NATS), and can be extracted into an independent service when needed.

```mermaid
graph TB
    subgraph "Surfaces (User-Facing)"
        A[Tauri Desktop App]
        B[Web UI - Next.js]
        C[Mobile - React Native / PWA]
        D[Voice - LiveKit Client]
        E[CLI]
    end

    subgraph "Gateway Layer"
        F[API Gateway - FastAPI]
        G[WebSocket Server]
        H[LiveKit Media Server]
    end

    subgraph "Cortex (Cognitive Core)"
        I[Planner]
        J[Reasoner / LLM Router]
        K[Executor]
        L[Reflector]
        M[Goal Manager]
        N[Context Assembler]
    end

    subgraph "Memory Layer"
        O[Working Memory - Redis]
        P[Episodic Memory - PostgreSQL]
        Q[Semantic Memory - pgvector]
        R[Knowledge Graph - Graphiti / Neo4j]
        S[Procedural Memory - PostgreSQL]
    end

    subgraph "Nervous System (Event Bus)"
        T[NATS JetStream]
    end

    subgraph "Skill Layer (MCP)"
        U[File System MCP]
        V[Browser Use MCP]
        W[GitHub MCP]
        X[Terminal MCP]
        Y[Home Assistant MCP]
        Z[Gmail MCP]
        AA[Calendar MCP]
        AB[Slack MCP]
        AC[Custom MCP Servers...]
    end

    subgraph "Infrastructure"
        AD[Ollama - Local Models]
        AE[Cloud LLM APIs]
        AF[Inngest - Workflow Engine]
        AG[PostgreSQL]
        AH[Redis]
        AI[NATS]
    end

    A & B & C & D & E --> F & G
    D --> H
    F & G --> I
    I --> J --> K
    K --> L --> I
    I --> M
    I --> N
    N --> O & P & Q & R
    K --> U & V & W & X & Y & Z & AA & AB & AC
    I & J & K & L -.-> T
    T -.-> O & P & Q & R & S
    J --> AD & AE
    K --> AF
```

### Architecture Principles

1. **The Cortex is the brain.** All user interactions flow through the Cortex, which plans, reasons, executes, and reflects.
2. **Memory is a first-class system.** Not an afterthought. Five distinct memory types, each optimized for its access pattern.
3. **Skills are MCP servers.** Every tool, integration, and automation is an MCP server. Third parties build MCP servers. Internal integrations are MCP servers.
4. **The Nervous System connects everything.** NATS JetStream provides pub/sub, request/reply, and persistent streams between all components.
5. **Surfaces are thin clients.** Desktop, mobile, web, voice, CLI — all are thin clients that connect to the same Cortex via API/WebSocket.

---

## 6. Component Diagrams

### 6.1 High-Level System Architecture

```mermaid
C4Context
    title Buddy System Context Diagram

    Person(user, "User", "Interacts via voice, desktop, mobile, CLI")

    System(jarvis, "Buddy AI OS", "Persistent AI operating system")

    System_Ext(llm_cloud, "Cloud LLMs", "OpenAI, Anthropic, Google")
    System_Ext(llm_local, "Local Models", "Ollama + open-weight models")
    System_Ext(ha, "Home Assistant", "Smart home control")
    System_Ext(github, "GitHub", "Code repositories")
    System_Ext(google, "Google Workspace", "Gmail, Calendar, Drive")
    System_Ext(slack, "Slack", "Team communication")
    System_Ext(browser, "Web Browsers", "Browser automation targets")

    Rel(user, jarvis, "Voice, Text, Vision")
    Rel(jarvis, llm_cloud, "API calls")
    Rel(jarvis, llm_local, "Local inference")
    Rel(jarvis, ha, "REST/WebSocket API")
    Rel(jarvis, github, "MCP / REST API")
    Rel(jarvis, google, "OAuth2 + API")
    Rel(jarvis, slack, "MCP / REST API")
    Rel(jarvis, browser, "CDP / Playwright")
```

### 6.2 Cortex Internal Architecture

```mermaid
graph LR
    subgraph "Cortex"
        direction TB
        INPUT[User Input] --> CA[Context Assembler]
        CA --> |"Assembled Context"| PLANNER[Planner]
        PLANNER --> |"Task Graph"| REASONER[Reasoner]
        REASONER --> |"Selected Action"| EXECUTOR[Executor]
        EXECUTOR --> |"Observation"| REFLECTOR[Reflector]
        REFLECTOR --> |"Evaluation"| PLANNER
        REFLECTOR --> |"Memory Write"| MW[Memory Writer]

        PLANNER --> GM[Goal Manager]
        GM --> PLANNER

        CA --> |reads| WM[Working Memory]
        CA --> |reads| SM[Semantic Memory]
        CA --> |reads| EM[Episodic Memory]
        CA --> |reads| KG[Knowledge Graph]

        MW --> WM & SM & EM & KG
    end

    EXECUTOR --> |"MCP tool_call"| TOOLS[MCP Skill Layer]
    TOOLS --> |"tool_result"| EXECUTOR
```

### 6.3 Memory System Architecture

```mermaid
graph TB
    subgraph "Active Memory (Hot Path)"
        WM[Working Memory<br/>Redis<br/>Current conversation + active context<br/>TTL: session]
    end

    subgraph "Warm Memory (Fast Retrieval)"
        EM[Episodic Memory<br/>PostgreSQL + pgvector<br/>Timestamped interaction logs<br/>Retention: 90 days active]
        SM[Semantic Memory<br/>pgvector<br/>Facts, preferences, knowledge<br/>Retention: permanent w/ decay]
    end

    subgraph "Cold Memory (Knowledge Base)"
        KG[Knowledge Graph<br/>Graphiti + Neo4j<br/>Temporal entity relationships<br/>Retention: permanent]
        PM[Procedural Memory<br/>PostgreSQL<br/>Learned workflows, tool patterns<br/>Retention: permanent]
        PRM[Project Memory<br/>PostgreSQL + pgvector<br/>Per-project context, decisions<br/>Retention: project lifetime]
    end

    subgraph "Background Processes"
        CONSOLIDATOR[Memory Consolidator<br/>Sleep-time compute]
        EXTRACTOR[Knowledge Extractor<br/>Fact extraction from episodes]
        DECAY[Decay Engine<br/>Importance-weighted forgetting]
    end

    WM -->|"Conversation ends"| EM
    EM -->|"Facts extracted"| SM
    EM -->|"Entities + relations"| KG
    EM -->|"Patterns learned"| PM

    CONSOLIDATOR --> EM & SM & KG
    EXTRACTOR --> EM
    DECAY --> SM & EM
```

---

## 7. Sequence Diagrams

### 7.1 Standard Conversation Flow

```mermaid
sequenceDiagram
    actor User
    participant Surface as Tauri/Web/Mobile
    participant API as API Gateway
    participant Cortex as Cortex
    participant CA as Context Assembler
    participant Memory as Memory Layer
    participant LLM as LLM Router
    participant MCP as MCP Skills

    User->>Surface: "Schedule a meeting with Raj tomorrow at 3pm"
    Surface->>API: POST /chat {message, session_id}
    API->>Cortex: process(message, session)

    Cortex->>CA: assemble_context(session)
    CA->>Memory: get_working_memory(session)
    CA->>Memory: search_semantic("meetings", "Raj")
    CA->>Memory: get_recent_episodes(limit=5)
    Memory-->>CA: {working_mem, relevant_facts, recent_history}
    CA-->>Cortex: assembled_context

    Cortex->>LLM: plan(context + message)
    LLM-->>Cortex: plan: [check_calendar, create_event, notify_user]

    Cortex->>MCP: tool_call(calendar.check_availability, {date: tomorrow, time: 3pm})
    MCP-->>Cortex: {available: true}

    Cortex->>MCP: tool_call(calendar.create_event, {title, date, time, attendees: [raj@...]})
    MCP-->>Cortex: {event_id: "abc123", link: "..."}

    Cortex->>Memory: write_episode({action: "scheduled_meeting", details: ...})
    Cortex->>Memory: update_knowledge_graph({Raj: {next_meeting: tomorrow_3pm}})

    Cortex-->>API: response: "Done! Meeting with Raj scheduled for tomorrow at 3 PM."
    API-->>Surface: SSE stream response
    Surface-->>User: Display + speak response
```

### 7.2 Voice Conversation with Barge-In

```mermaid
sequenceDiagram
    actor User
    participant Mic as Microphone
    participant LK as LiveKit Agent
    participant VAD as Silero VAD
    participant STT as Whisper/Deepgram
    participant Cortex as Cortex
    participant TTS as Piper/ElevenLabs
    participant Speaker as Speaker

    User->>Mic: "Hey Buddy" (wake word)
    Mic->>LK: Audio stream begins
    LK->>VAD: Voice Activity Detection
    VAD-->>LK: speech_start

    User->>Mic: "What's on my calendar today?"
    LK->>STT: Streaming audio chunks
    STT-->>LK: Partial: "What's on my"
    STT-->>LK: Final: "What's on my calendar today?"

    LK->>Cortex: process("What's on my calendar today?")
    Cortex-->>LK: Streaming response tokens

    LK->>TTS: "You have three meetings today..."
    TTS-->>Speaker: Audio stream
    Speaker->>User: "You have three meetings today. First at—"

    User->>Mic: "Skip to the last one" (BARGE-IN)
    VAD-->>LK: speech_start (interruption detected)
    LK->>TTS: CANCEL current stream
    LK->>STT: Process new utterance
    STT-->>LK: "Skip to the last one"

    LK->>Cortex: process("Skip to the last one", context: previous_response)
    Cortex-->>LK: "Your last meeting is at 5 PM with the design team."
    LK->>TTS: Stream response
    TTS-->>Speaker: Audio
    Speaker->>User: "Your last meeting is at 5 PM with the design team."
```

### 7.3 Proactive Suggestion Flow

```mermaid
sequenceDiagram
    participant Scheduler as Cron / Inngest
    participant Cortex as Cortex
    participant Memory as Memory Layer
    participant MCP as MCP Skills
    participant NATS as Event Bus
    participant Surface as User Surface

    Scheduler->>Cortex: trigger(proactive_check)

    Cortex->>Memory: get_active_goals()
    Memory-->>Cortex: [{goal: "Prepare quarterly report", deadline: "July 15"}]

    Cortex->>Memory: get_user_patterns()
    Memory-->>Cortex: {typical_work_hours: "9-18", current_time: "09:00"}

    Cortex->>MCP: tool_call(calendar.get_today)
    MCP-->>Cortex: {meetings: [{10am: standup}, {2pm: 1:1}]}

    Cortex->>MCP: tool_call(github.get_recent_activity)
    MCP-->>Cortex: {open_prs: 2, reviews_requested: 1}

    Cortex->>Cortex: reason(goals + schedule + activity)
    Note over Cortex: "User has free time 11am-2pm.<br/>Quarterly report deadline in 7 days.<br/>1 PR review pending."

    Cortex->>NATS: publish(suggestion, {priority: medium, message: "..."})
    NATS->>Surface: notification
    Surface->>Surface: Show subtle suggestion card
    Note over Surface: "Good morning! You have a 3-hour block<br/>before your 1:1. Your quarterly report is<br/>due in 7 days — want to start an outline?"
```

---

## 8. Database Design

### 8.1 PostgreSQL Schema

```sql
-- Core: Users and Sessions
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username TEXT UNIQUE NOT NULL,
    display_name TEXT,
    preferences JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    surface TEXT NOT NULL, -- 'desktop', 'mobile', 'voice', 'cli', 'web'
    started_at TIMESTAMPTZ DEFAULT now(),
    ended_at TIMESTAMPTZ,
    metadata JSONB DEFAULT '{}'
);

-- Episodic Memory: Conversation History
CREATE TABLE episodes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    session_id UUID REFERENCES sessions(id),
    role TEXT NOT NULL, -- 'user', 'assistant', 'system', 'tool'
    content TEXT NOT NULL,
    embedding vector(1536),
    tool_calls JSONB, -- [{name, args, result}]
    importance_score FLOAT DEFAULT 0.5,
    created_at TIMESTAMPTZ DEFAULT now(),
    consolidated BOOLEAN DEFAULT false,
    decay_factor FLOAT DEFAULT 1.0
);

CREATE INDEX idx_episodes_embedding ON episodes
    USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
CREATE INDEX idx_episodes_user_time ON episodes(user_id, created_at DESC);
CREATE INDEX idx_episodes_importance ON episodes(user_id, importance_score DESC);

-- Semantic Memory: Extracted Facts and Knowledge
CREATE TABLE semantic_memories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    category TEXT NOT NULL, -- 'preference', 'fact', 'skill', 'relationship', 'identity'
    content TEXT NOT NULL,
    embedding vector(1536),
    confidence FLOAT DEFAULT 0.8,
    source_episode_ids UUID[], -- provenance tracking
    valid_from TIMESTAMPTZ DEFAULT now(),
    valid_until TIMESTAMPTZ, -- NULL = still valid
    importance_score FLOAT DEFAULT 0.5,
    access_count INTEGER DEFAULT 0,
    last_accessed TIMESTAMPTZ DEFAULT now(),
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX idx_semantic_embedding ON semantic_memories
    USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
CREATE INDEX idx_semantic_category ON semantic_memories(user_id, category);

-- Procedural Memory: Learned Workflows and Patterns
CREATE TABLE procedural_memories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    name TEXT NOT NULL,
    description TEXT,
    trigger_pattern TEXT, -- When to suggest this procedure
    steps JSONB NOT NULL, -- [{action, tool, args, condition}]
    success_count INTEGER DEFAULT 0,
    failure_count INTEGER DEFAULT 0,
    last_used TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Goals: Active User Goals
CREATE TABLE goals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    title TEXT NOT NULL,
    description TEXT,
    status TEXT DEFAULT 'active', -- 'active', 'completed', 'paused', 'abandoned'
    priority INTEGER DEFAULT 5, -- 1-10
    deadline TIMESTAMPTZ,
    parent_goal_id UUID REFERENCES goals(id),
    progress FLOAT DEFAULT 0.0, -- 0.0 to 1.0
    milestones JSONB DEFAULT '[]',
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- Audit Log: Every action taken
CREATE TABLE audit_log (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID REFERENCES users(id),
    session_id UUID REFERENCES sessions(id),
    action_type TEXT NOT NULL, -- 'tool_call', 'memory_write', 'approval_request', 'system_event'
    action_name TEXT NOT NULL,
    action_args JSONB,
    result JSONB,
    risk_level TEXT, -- 'low', 'medium', 'high', 'critical'
    approved_by TEXT, -- 'auto', 'user', 'policy'
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX idx_audit_user_time ON audit_log(user_id, created_at DESC);

-- MCP Tool Registry
CREATE TABLE tool_registry (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    server_name TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    description TEXT,
    input_schema JSONB,
    risk_level TEXT DEFAULT 'low',
    requires_approval BOOLEAN DEFAULT false,
    enabled BOOLEAN DEFAULT true,
    invocation_count INTEGER DEFAULT 0,
    last_invoked TIMESTAMPTZ,
    registered_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE(server_name, tool_name)
);
```

### 8.2 Redis Schema (Working Memory)

```
# Active session context
session:{session_id}:messages    → List of recent messages (capped at 50)
session:{session_id}:context     → Hash of assembled context
session:{session_id}:plan        → Current active plan (JSON)
session:{session_id}:tools       → Set of recently used tools

# User state
user:{user_id}:active_session    → Current session ID
user:{user_id}:preferences       → Cached preferences hash
user:{user_id}:active_goals      → Sorted set of goals by priority

# System state
system:model_routing             → Current model routing config
system:rate_limits               → Rate limit counters per provider
system:feature_flags             → Feature flag hash

# TTLs
# session:* → 24 hours after last activity
# user:preferences → 1 hour (refresh from PostgreSQL)
```

### 8.3 Knowledge Graph Schema (Graphiti / Neo4j)

```
Node Types:
├── Person        {name, relationship, contact_info, last_interaction}
├── Project       {name, status, technologies, start_date, deadline}
├── Organization  {name, role, domain}
├── Topic         {name, user_expertise_level, interest_level}
├── Place         {name, type, significance}
├── Device        {name, type, location, capabilities}
├── Tool          {name, proficiency, frequency_of_use}
└── Event         {name, date, participants, outcome}

Edge Types:
├── KNOWS         Person → Person    {since, strength, context}
├── WORKS_ON      Person → Project   {role, since}
├── WORKS_AT      Person → Org       {role, since, until}
├── INTERESTED_IN Person → Topic     {depth, since}
├── PREFERS       Person → *         {context, strength}
├── LOCATED_AT    Device → Place     {since}
├── USES          Person → Tool      {frequency, proficiency}
├── ATTENDED      Person → Event     {role}
└── RELATED_TO    * → *              {type, strength}

All edges carry:
├── valid_from    TIMESTAMPTZ  (when this became true)
├── valid_until   TIMESTAMPTZ  (when this stopped being true, NULL = current)
├── confidence    FLOAT        (0.0 - 1.0)
├── source        TEXT         (which episode/extraction created this)
└── created_at    TIMESTAMPTZ  (when the system learned this)
```

---

## 9. Service Responsibilities

### Service Map

| Service | Language | Responsibility | Deployment |
|---|---|---|---|
| **Cortex** | Python | Cognitive core: planning, reasoning, execution, reflection | Core process |
| **Memory Service** | Python | Read/write all memory stores, consolidation, decay | Core process (extractable) |
| **API Gateway** | Python (FastAPI) | HTTP + WebSocket endpoints, auth, rate limiting | Core process |
| **Voice Pipeline** | Python + Rust | LiveKit agent, STT/TTS orchestration, VAD | Separate process |
| **MCP Host** | Python | MCP client management, tool discovery, tool routing | Core process |
| **Skill Runtime** | Docker / WASM | Isolated execution of MCP servers | Containers |
| **Workflow Engine** | Inngest (SaaS) or self-hosted | Scheduled tasks, long-running workflows, cron | External service |
| **Desktop Shell** | Rust + TypeScript | Tauri app, system tray, hotkeys, notifications | User device |
| **Web UI** | TypeScript (Next.js) | Browser-based interface | Static + API |
| **Mobile Companion** | React Native / PWA | Notification relay, quick actions, voice | User device |

### Service Communication Matrix

```mermaid
graph LR
    subgraph "Synchronous (Request/Reply)"
        API -->|HTTP/gRPC| Cortex
        Cortex -->|MCP JSON-RPC| Skills
        Cortex -->|HTTP| LLM[LLM Providers]
        Cortex -->|SQL| PG[PostgreSQL]
        Cortex -->|Redis Protocol| RD[Redis]
    end

    subgraph "Asynchronous (Event Bus)"
        Cortex -->|NATS pub| NATS
        NATS -->|sub| Memory[Memory Service]
        NATS -->|sub| Surfaces[All Surfaces]
        NATS -->|sub| Workflow[Inngest]
        Memory -->|NATS pub| NATS
    end

    subgraph "Real-Time (Streaming)"
        Voice[Voice Pipeline] -->|WebRTC| LK[LiveKit]
        LK -->|WebRTC| Client[User Device]
        API -->|SSE/WebSocket| Client
    end
```

---

## 10. Agent Architecture

### 10.1 The Cortex — Not a Traditional Agent Framework

> [!IMPORTANT]
> Buddy does NOT use a traditional multi-agent framework where agents are autonomous entities competing for resources. Instead, it uses a **single cognitive loop** (the Cortex) that can **delegate to specialist modules** when domain expertise is needed.

**Why not multi-agent?**

| Multi-Agent Problem | Our Solution |
|---|---|
| Agents may conflict | Single Cortex makes all decisions |
| Unclear accountability | One decision-maker, clear audit trail |
| Communication overhead | In-process function calls, not network hops |
| Debugging difficulty | Single execution trace |
| Context fragmentation | Unified memory access |

**When we DO use multiple agents:**
- **Browser automation** — Browser Use runs as a sub-agent in a sandboxed environment
- **Code execution** — OpenHands-style sandboxed coding agent
- **Research tasks** — Spawn parallel research sub-agents that report back to the Cortex

### 10.2 Cortex Components

```mermaid
graph TB
    subgraph "Cortex Cognitive Loop"
        direction LR

        subgraph "1. Perceive"
            CA[Context Assembler]
            WM[Working Memory<br/>Read]
        end

        subgraph "2. Plan"
            PL[Planner<br/>Decompose intent<br/>into task graph]
            GM[Goal Manager<br/>Active goals,<br/>priorities, deadlines]
        end

        subgraph "3. Decide"
            RE[Reasoner<br/>Select best action<br/>from task graph]
            MR[Model Router<br/>Pick optimal LLM<br/>for this task]
        end

        subgraph "4. Act"
            EX[Executor<br/>Execute tool calls<br/>via MCP]
            ER[Error Recovery<br/>Retry, fallback,<br/>ask user]
        end

        subgraph "5. Reflect"
            RF[Reflector<br/>Evaluate outcome<br/>vs expectation]
            MW[Memory Writer<br/>Persist learnings]
        end

        CA --> PL --> RE --> EX --> RF
        RF -->|"needs replanning"| PL
        RF -->|"task complete"| MW
        GM -.-> PL
        MR -.-> RE
        ER -.-> EX
    end
```

### 10.3 Planner Design

The Planner operates in three modes:

**1. Reactive Mode** (Simple queries)
```
User: "What time is it in Tokyo?"
Plan: [single_llm_call] → respond
```

**2. Sequential Mode** (Multi-step tasks)
```
User: "Book a restaurant for dinner with Sarah this Friday"
Plan:
  1. search_semantic_memory("Sarah", "food preferences")
  2. search_calendar("Friday evening", check_availability)
  3. search_restaurants(cuisine, location, date)
  4. present_options_to_user()
  5. await_user_selection()
  6. make_reservation()
  7. create_calendar_event()
  8. notify_sarah()
```

**3. DAG Mode** (Complex tasks with parallelism)
```
User: "Prepare a brief on our competitor's latest product launches"
Plan (DAG):
  ┌→ browser_search("competitor A latest products") ──┐
  ├→ browser_search("competitor B latest products") ──┤
  ├→ search_email("competitor", last_30_days)        ──┤→ synthesize_report() → present
  └→ search_slack("#competitive-intel", last_30_days)──┘
```

### 10.4 Model Router

The Model Router selects the optimal LLM based on task characteristics:

| Task Type | Preferred Model | Fallback | Reasoning |
|---|---|---|---|
| Simple Q&A | Local (Qwen3-8B via Ollama) | GPT-4o-mini | Speed + privacy |
| Complex reasoning | Claude Opus / o3 | GPT-4o | Accuracy for planning |
| Code generation | Claude Opus / Codestral | GPT-4o | Code quality |
| Creative writing | Claude Opus | GPT-4o | Nuance |
| Vision / screen understanding | GPT-4o / Gemini 2.5 | Claude Opus | Vision capability |
| Voice (real-time S2S) | GPT-4o Realtime / Gemini Live | STT→LLM→TTS pipeline | Latency |
| Summarization | Local (Qwen3-8B) | GPT-4o-mini | Cost efficiency |
| Embedding | Local (nomic-embed) | OpenAI ada-003 | Privacy + cost |

**Routing Logic:**
```python
def route_model(task: Task) -> ModelConfig:
    if user.prefers_local and task.privacy_sensitive:
        return local_model(task.complexity)
    if task.requires_vision:
        return vision_model()
    if task.requires_realtime_voice:
        return realtime_speech_model()
    if task.complexity == "simple":
        return cheapest_capable_model()
    if task.complexity == "complex":
        return most_capable_model()
    return default_model()
```

### 10.5 Multi-Agent Framework Comparison

| Framework | Verdict | Reasoning |
|---|---|---|
| **LangGraph** | **Use for complex workflows** | Best for stateful, approval-gated multi-step processes. Overkill for simple tool calls. |
| **OpenAI Agents SDK** | **Don't use** | Vendor lock-in to OpenAI. Against principle of vendor independence. |
| **CrewAI** | **Don't use** | Role metaphor (researcher, writer) is limiting. Our Cortex is more flexible. |
| **AutoGen** | **Don't use** | Research-oriented. Not production-grade enough for a persistent OS. |
| **Mastra** | **Consider for TypeScript sub-agents** | Good if we need Node.js agent workers. |
| **Letta** | **Integrate memory concepts only** | Best memory architecture in the space. Use the ideas, not the framework. |
| **Custom Cortex** | **Primary approach** | Maximum flexibility. Custom cognitive loop with LangGraph for complex workflows. |
| **MCP** | **Universal tool protocol** | All integrations are MCP servers. No exceptions. |

---

## 11. Memory Architecture

### 11.1 Memory Types

| Memory Type | Analogy | Storage | Access Pattern | Example |
|---|---|---|---|---|
| **Working Memory** | RAM | Redis | Read/write every interaction | Current conversation, active plan |
| **Episodic Memory** | Diary | PostgreSQL + pgvector | Append-mostly, search by similarity + time | "Last Tuesday, user asked about React hooks" |
| **Semantic Memory** | Encyclopedia | pgvector | Read-heavy, search by similarity | "User prefers dark mode", "User knows Python" |
| **Procedural Memory** | Muscle memory | PostgreSQL | Triggered by patterns | "When user says 'deploy', run this workflow" |
| **Knowledge Graph** | Mental model | Graphiti + Neo4j | Graph traversal + hybrid search | "Raj works at Acme, met at conference in March" |
| **Project Memory** | Notebook | PostgreSQL + pgvector | Scoped to project | "In project X, we decided to use FastAPI because..." |
| **Preference Memory** | Taste | Semantic Memory (subset) | Pattern matching | "User likes concise answers", "User prefers TypeScript" |
| **Relationship Memory** | Social network | Knowledge Graph (subset) | Graph traversal | "Sarah is user's colleague, prefers email contact" |
| **Reflection Memory** | Self-awareness | PostgreSQL | Periodic review | "I tend to over-explain. User prefers brevity." |

### 11.2 Memory Lifecycle

```mermaid
stateDiagram-v2
    [*] --> WorkingMemory: User interaction
    WorkingMemory --> EpisodicMemory: Session ends / buffer full
    EpisodicMemory --> SemanticMemory: Knowledge extraction (sleep-time)
    EpisodicMemory --> KnowledgeGraph: Entity/relation extraction (sleep-time)
    EpisodicMemory --> ProceduralMemory: Pattern detection (sleep-time)

    SemanticMemory --> Decay: Low importance + no access
    EpisodicMemory --> Decay: Old + low importance
    Decay --> Archived: Below threshold
    Archived --> [*]: Permanently forgotten

    SemanticMemory --> SemanticMemory: Contradiction resolution
    KnowledgeGraph --> KnowledgeGraph: Temporal edge updates
```

### 11.3 Memory Consolidation (Sleep-Time Compute)

Inspired by Letta's sleep-time compute, Buddy performs background memory processing during idle periods:

**Phase 1: Extraction** (runs every 30 minutes during idle)
```
FOR each unconsolidated episode batch:
  1. Extract facts → Semantic Memory
  2. Extract entities and relationships → Knowledge Graph
  3. Detect recurring patterns → Procedural Memory
  4. Score importance (recency × relevance × emotional weight)
  5. Mark episodes as consolidated
```

**Phase 2: Consolidation** (runs daily at 3 AM or user-configured)
```
1. Merge duplicate/near-duplicate semantic memories
2. Resolve contradictions (newer facts override older with lower confidence)
3. Update knowledge graph edge weights and temporal bounds
4. Prune episodic memories below importance threshold
5. Generate reflection summaries ("This week I helped user with...")
6. Update user model (preferences, expertise levels, communication style)
```

**Phase 3: Decay** (runs weekly)
```
FOR each memory:
  decay_factor = base_decay ^ (days_since_last_access / half_life)
  effective_importance = importance_score * decay_factor * access_frequency_bonus
  IF effective_importance < threshold:
    archive_memory(memory)
```

### 11.4 Context Assembly Strategy

When the Cortex needs to process a user request, the Context Assembler builds the optimal context window:

```
Total context budget: ~120K tokens (model dependent)

Allocation:
├── System prompt + personality:        ~2K tokens (fixed)
├── User profile + preferences:         ~1K tokens (cached)
├── Active goals:                       ~500 tokens (cached)
├── Working memory (recent messages):   ~8K tokens (last N messages)
├── Retrieved semantic memories:        ~4K tokens (top-K by relevance)
├── Retrieved episodic memories:        ~4K tokens (top-K by relevance + recency)
├── Knowledge graph context:            ~2K tokens (relevant subgraph)
├── Tool descriptions (active MCP):     ~3K tokens (filtered by relevance)
├── Project context (if applicable):    ~2K tokens
└── Reserved for output:                ~remaining tokens
```

**Retrieval Strategy:**
1. **Embedding search** on user message → top-K semantic + episodic memories
2. **Graph traversal** on detected entities → relevant knowledge graph neighborhoods
3. **Recency bias** → recent episodes weighted higher
4. **Importance filter** → only memories above importance threshold
5. **Deduplication** → remove redundant memories
6. **Compression** → summarize long memories to fit budget

---

## 12. Plugin Architecture

### 12.1 MCP as the Universal Plugin Protocol

> [!IMPORTANT]
> Every integration in Buddy is an MCP server. No exceptions. This means every tool — from file system access to GitHub to smart home — speaks the same protocol and is discoverable, composable, and replaceable.

### 12.2 Plugin Packaging Comparison

| Approach | Isolation | Performance | Dev Experience | Security | Verdict |
|---|---|---|---|---|---|
| **MCP over stdio** | Process-level | Excellent (no network) | Simple (any language) | Moderate | **Default for trusted plugins** |
| **MCP over HTTP** | Network-level | Good (HTTP overhead) | Simple (any language) | Good (can firewall) | **Default for remote/untrusted plugins** |
| **Docker container** | OS-level | Good (container overhead) | Moderate (Dockerfile needed) | Excellent (full isolation) | **For untrusted/heavy plugins** |
| **WebAssembly** | Sandbox-level | Excellent (near-native) | Hard (limited language support) | Excellent (memory-safe sandbox) | **Future — when ecosystem matures** |
| **gRPC services** | Network-level | Excellent (binary protocol) | Moderate (protobuf schema needed) | Good | **For high-throughput internal services** |
| **Node packages** | None | Excellent | Excellent | Terrible | **Never for plugins** |
| **Spring Boot services** | Network-level | Poor (JVM overhead per plugin) | Hard (Java boilerplate) | Good | **Never — too heavy** |

### 12.3 Plugin Manifest

Every MCP plugin ships with a manifest:

```json
{
  "name": "jarvis-github",
  "version": "1.2.0",
  "description": "GitHub integration for Buddy",
  "author": "jarvis-community",
  "license": "MIT",
  "transport": "stdio",
  "runtime": "python",
  "entry": "server.py",
  "capabilities": {
    "tools": true,
    "resources": true,
    "prompts": false
  },
  "permissions": {
    "network": ["api.github.com"],
    "filesystem": [],
    "env_vars": ["GITHUB_TOKEN"]
  },
  "risk_levels": {
    "github.list_repos": "low",
    "github.create_issue": "medium",
    "github.merge_pr": "high",
    "github.delete_repo": "critical"
  }
}
```

### 12.4 Plugin Lifecycle

```mermaid
graph LR
    A[Discover] -->|"Plugin registry<br/>or local install"| B[Install]
    B -->|"Download + verify<br/>signature"| C[Configure]
    C -->|"Set credentials,<br/>permissions"| D[Register]
    D -->|"MCP capability<br/>negotiation"| E[Active]
    E -->|"User disables<br/>or update available"| F[Disabled]
    F -->|"User re-enables"| E
    F -->|"User uninstalls"| G[Removed]
```

### 12.5 Built-In Skills (MCP Servers)

| Skill | Category | Priority | Implementation |
|---|---|---|---|
| **filesystem** | System | MVP | Built-in MCP server |
| **terminal** | System | MVP | Built-in MCP server |
| **browser** | Automation | v1 | Wrapper around Browser Use |
| **github** | Development | v1 | Community MCP server |
| **gmail** | Communication | v1 | Community MCP server |
| **calendar** | Productivity | v1 | Community MCP server |
| **slack** | Communication | v1 | Community MCP server |
| **home-assistant** | Smart Home | v2 | Wrapper around HA REST API |
| **docker** | DevOps | v2 | Built-in MCP server |
| **code-executor** | Development | v2 | Sandboxed OpenHands-style |
| **knowledge-base** | Memory | v2 | Internal MCP for document ingestion |
| **finance** | Personal | v3 | Community MCP server |
| **health** | Personal | v3 | Community MCP server |
| **whatsapp** | Communication | v3 | Community MCP server (API-dependent) |

---

## 13. Security Model

### 13.1 Threat Model

| Threat | Impact | Mitigation |
|---|---|---|
| **Prompt injection via tools** | Agent executes malicious actions | Input sanitization, output validation, tool sandboxing |
| **Credential theft** | Access to user's services | OS keychain storage, encrypted at rest, no plaintext |
| **Memory poisoning** | Corrupted knowledge base | Provenance tracking, confidence scoring, user review |
| **Unauthorized tool use** | Destructive actions (delete repo, send email) | Risk-level classification, approval workflow |
| **Data exfiltration** | Private data sent to unauthorized endpoints | Network allowlisting per plugin, audit logging |
| **Supply chain attack** | Malicious MCP plugin | Plugin signing, sandboxed execution, manifest review |
| **Local model compromise** | Adversarial model outputs | Model verification, output filtering |

### 13.2 Permission Model

```mermaid
graph TB
    subgraph "Risk Levels"
        R1[🟢 LOW<br/>Read-only operations<br/>Auto-approved]
        R2[🟡 MEDIUM<br/>Create/modify operations<br/>Auto-approved with logging]
        R3[🟠 HIGH<br/>Destructive or external operations<br/>Requires user approval]
        R4[🔴 CRITICAL<br/>Irreversible or financial operations<br/>Requires explicit confirmation + reason]
    end

    subgraph "Examples"
        R1 --- E1[Read file, list repos, check calendar]
        R2 --- E2[Create issue, send Slack message, create file]
        R3 --- E3[Merge PR, delete file, modify automation]
        R4 --- E4[Delete repo, send bulk email, transfer money, execute arbitrary code]
    end
```

### 13.3 Approval Workflow

```mermaid
sequenceDiagram
    participant Cortex
    participant Policy as Policy Engine
    participant User
    participant Audit as Audit Log

    Cortex->>Policy: request_permission(tool, args, context)
    Policy->>Policy: evaluate(risk_level, user_policy, tool_history)

    alt LOW risk
        Policy-->>Cortex: APPROVED (auto)
        Cortex->>Audit: log(action, auto_approved)
    else MEDIUM risk
        Policy-->>Cortex: APPROVED (auto, logged)
        Cortex->>Audit: log(action, auto_approved, flagged_for_review)
    else HIGH risk
        Policy-->>User: "JARVIS wants to merge PR #42. Allow?"
        User-->>Policy: APPROVE / DENY / MODIFY
        Policy-->>Cortex: decision
        Cortex->>Audit: log(action, user_decision, reason)
    else CRITICAL risk
        Policy-->>User: "JARVIS wants to delete repository 'prod-api'. This is IRREVERSIBLE. Type 'DELETE prod-api' to confirm."
        User-->>Policy: typed confirmation
        Policy-->>Cortex: decision
        Cortex->>Audit: log(action, explicit_confirmation, full_context)
    end
```

### 13.4 Credential Management

| Credential Type | Storage | Access |
|---|---|---|
| API keys (OpenAI, etc.) | OS Keychain (macOS Keychain, Windows Credential Manager, libsecret) | Cortex process only |
| OAuth tokens | Encrypted PostgreSQL table | Per-session token refresh |
| MCP plugin secrets | Environment variables injected at runtime | Plugin process only |
| User passwords | Never stored | Never requested |
| Local model weights | Filesystem (Ollama managed) | Ollama process only |

### 13.5 Plugin Sandboxing

```
Trusted Plugins (stdio transport):
├── Run as child process of Cortex
├── Inherit limited environment variables (only declared in manifest)
├── No network access unless explicitly declared
├── Filesystem access limited to declared paths
└── Monitored via process resource limits

Untrusted Plugins (Docker transport):
├── Run in isolated Docker container
├── No host network access (bridged network with allowlist)
├── Read-only filesystem (except declared volumes)
├── CPU and memory limits enforced
├── No access to host Docker socket
└── Communication only via MCP over HTTP
```

---

## 14. Performance Model

### 14.1 Latency Budgets

| Interaction Type | Target Latency | Budget Breakdown |
|---|---|---|
| **Text response (first token)** | < 500ms | Context assembly: 50ms, LLM TTFT: 300ms, network: 100ms, overhead: 50ms |
| **Voice response (first audio)** | < 800ms | STT finalization: 200ms, LLM TTFT: 300ms, TTS first chunk: 200ms, overhead: 100ms |
| **Tool execution (simple)** | < 2s | Planning: 200ms, tool call: 1500ms, response: 300ms |
| **Tool execution (complex)** | < 10s | Planning: 500ms, multi-tool: 8000ms, synthesis: 1500ms |
| **Proactive suggestion** | < 5s (background) | Scheduled, not user-blocking |
| **Memory retrieval** | < 100ms | Redis: 1ms, pgvector: 30ms, graph: 50ms, assembly: 20ms |

### 14.2 Performance Strategies

**1. Streaming Everything**
- LLM responses stream token-by-token via SSE/WebSocket
- TTS audio streams in chunks (not waiting for full text)
- Tool results stream as they complete

**2. Speculative Execution**
```python
async def speculative_respond(message: str):
    # Start assembling context immediately
    context_task = asyncio.create_task(assemble_context(message))
    
    # Speculatively start embedding the message
    embedding_task = asyncio.create_task(embed(message))
    
    # If message looks like a simple query, start LLM call early
    if classify_simple(message):
        early_response = asyncio.create_task(quick_llm_call(message))
    
    context = await context_task
    # Cancel early response if context changes the plan
    ...
```

**3. Parallel Memory Retrieval**
```python
async def assemble_context(message: str):
    embedding = await embed(message)
    
    # All memory retrievals in parallel
    semantic, episodic, graph, working = await asyncio.gather(
        search_semantic(embedding, top_k=10),
        search_episodic(embedding, top_k=5, recency_bias=0.7),
        traverse_graph(extract_entities(message)),
        get_working_memory(session_id)
    )
    
    return merge_and_deduplicate(semantic, episodic, graph, working)
```

**4. Model Routing for Speed**
- Simple queries → local model (Ollama, ~100ms TTFT)
- Complex queries → cloud model (with streaming)
- Embedding → local model always (privacy + speed)

**5. Intelligent Caching**
```
Layer 1: Redis (1ms)    → Working memory, recent tool results, user preferences
Layer 2: pgvector (30ms) → Semantic search results (cached embeddings)
Layer 3: LLM cache (0ms) → Exact query match cache (for repeated questions)
Layer 4: Tool cache (0ms) → Idempotent tool results with TTL
```

**6. GPU Utilization**
```
Local inference (Ollama):
├── Primary: NVIDIA GPU (CUDA) or Apple Silicon (Metal)
├── Fallback: CPU with quantized models (GGUF Q4_K_M)
└── Memory: 8GB VRAM minimum for 8B models

Embedding:
├── Batched embedding generation
├── GPU-accelerated when available
└── Cached aggressively (embeddings rarely change)

Voice:
├── Whisper: GPU-accelerated STT
├── Piper: CPU-based TTS (fast enough without GPU)
└── VAD: CPU-based Silero (< 1ms per frame)
```

---

## 15. Deployment Architecture

### 15.1 Deployment Modes

```mermaid
graph TB
    subgraph "Mode 1: Personal (Default)"
        P1[Docker Compose on localhost]
        P1 --> P2[PostgreSQL container]
        P1 --> P3[Redis container]
        P1 --> P4[NATS container]
        P1 --> P5[Cortex container]
        P1 --> P6[Ollama sidecar]
        P1 --> P7[Tauri desktop app]
    end

    subgraph "Mode 2: Power User"
        PU1[Docker Compose + GPU passthrough]
        PU1 --> PU2[All of Mode 1]
        PU1 --> PU3[LiveKit server]
        PU1 --> PU4[Neo4j container]
        PU1 --> PU5[Home Assistant bridge]
    end

    subgraph "Mode 3: Cloud Hybrid"
        C1[Local: Tauri + Ollama]
        C2[Cloud: Managed services]
        C1 --> C2
        C2 --> C3[PostgreSQL managed]
        C2 --> C4[Redis managed]
        C2 --> C5[NATS managed]
        C2 --> C6[Cortex on cloud VM]
    end
```

### 15.2 Docker Compose (Default)

```yaml
# Simplified representation
services:
  cortex:
    build: ./cortex
    ports: ["8000:8000"]
    environment:
      - DATABASE_URL=postgresql://...
      - REDIS_URL=redis://redis:6379
      - NATS_URL=nats://nats:4222
      - OLLAMA_URL=http://ollama:11434
    depends_on: [postgres, redis, nats]
    
  postgres:
    image: pgvector/pgvector:pg16
    volumes: ["pgdata:/var/lib/postgresql/data"]
    
  redis:
    image: redis:7-alpine
    volumes: ["redisdata:/data"]
    
  nats:
    image: nats:2-alpine
    command: ["--jetstream"]
    
  ollama:
    image: ollama/ollama
    volumes: ["ollama_models:/root/.ollama"]
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]
```

### 15.3 System Requirements

| Tier | CPU | RAM | GPU | Storage | Experience |
|---|---|---|---|---|---|
| **Minimum** | 4 cores | 8 GB | None (CPU inference) | 20 GB | Text only, cloud LLMs, basic features |
| **Recommended** | 8 cores | 16 GB | 8 GB VRAM | 50 GB | Local 8B models, voice, all features |
| **Optimal** | 12+ cores | 32 GB | 16+ GB VRAM | 100 GB | Local 30B+ models, fast everything |

---

## 16. Technology Decision Matrix

### 16.1 Core Technology Decisions

| Category | Chosen | Rejected | Reasoning |
|---|---|---|---|
| **Cognitive Core Language** | Python (FastAPI) | Spring Boot, Node.js, Go | Best AI/ML ecosystem. Largest contributor pool. FastAPI has async support comparable to Node.js. All major AI frameworks (LangGraph, Letta, transformers) are Python-first. |
| **Desktop Framework** | Tauri v2 | Electron | 10x smaller bundle (3MB vs 200MB). 5x less RAM (50MB vs 400MB). Rust backend provides security. System webview eliminates Chromium tax. |
| **Event Bus** | NATS JetStream | Kafka, Redis Streams, RabbitMQ | Single binary deployment. JetStream adds persistence when needed. 1-5ms latency. No JVM. Perfect for personal to small-team scale. |
| **Workflow Engine** | Inngest | Temporal, custom | No infrastructure to manage. No strict determinism requirement (critical for LLM calls). Lower learning curve. Self-hostable. |
| **Knowledge Graph** | Graphiti + Neo4j | Custom pgvector, SurrealDB | Temporal awareness built-in. Hybrid retrieval (vector + graph + text). Proven at Zep. Neo4j is the most mature graph DB. |
| **Voice Infrastructure** | LiveKit | Custom WebRTC, Twilio | Open-source. WebRTC-native. Agent SDK handles turn-taking and barge-in. Supports both STT→LLM→TTS and native S2S models. |
| **Browser Automation** | Browser Use + Playwright | Custom CDP, Selenium | Production-grade agent-browser framework. Playwright handles the execution layer. Browser Use handles the cognitive layer. |
| **Smart Home** | Home Assistant API | Custom, Z-Wave/Zigbee direct | 2000+ device integrations already built. Active community of 500K+. Wyoming protocol for voice. Don't rebuild what exists. |
| **IDE Integration** | Continue.dev + MCP | Custom LSP, VS Code extension | Continue is the leading open-source AI IDE extension. MCP-native. Supports VS Code, JetBrains, Neovim. |
| **Primary Database** | PostgreSQL 16 + pgvector | MySQL, MongoDB, SurrealDB | Battle-tested. pgvector for embeddings. JSONB for flexible schemas. Extensions ecosystem. |
| **Cache / Working Memory** | Redis 7 | Memcached, DragonflyDB | Pub/sub for real-time events. Sorted sets for priority queues. Streams as backup event bus. Lua scripting. |
| **Web Frontend** | Next.js 15 | Remix, SvelteKit, Astro | React ecosystem maturity. Server components. App router. Vercel deployment option. Largest community. |
| **Mobile** | React Native (with Expo) + PWA | Flutter, Swift/Kotlin native | Code sharing with web (React). Expo for rapid development. PWA as fallback for minimal footprint. |
| **LLM Integration** | LiteLLM proxy | Direct API calls | Unified API across 100+ providers. Caching, rate limiting, fallback built-in. Model-agnostic from day 1. |
| **Observability** | Langfuse | LangSmith, Phoenix, Helicone | Open-source. Self-hostable. Traces, evaluations, prompt management. Critical for debugging AI systems. |

### 16.2 Voice Stack Decision

| Component | Local Option | Cloud Option | Recommended Default |
|---|---|---|---|
| **Wake Word** | OpenWakeWord | — | Local (always local for privacy) |
| **VAD** | Silero VAD | — | Local (< 1ms, always local) |
| **STT** | Faster-Whisper (large-v3) | Deepgram Nova-3 | Cloud for accuracy, local fallback |
| **TTS** | Piper | ElevenLabs, Cartesia | Local for privacy, cloud for quality |
| **Conversation Agent** | Ollama (Qwen3-8B) | GPT-4o Realtime, Gemini Live | Cloud for quality, local for privacy |
| **Transport** | LiveKit (self-hosted) | LiveKit Cloud | Self-hosted default |

---

## 17. Risks

### 17.1 Risk Register

| Risk | Probability | Impact | Mitigation |
|---|---|---|---|
| **Scope creep** — trying to build everything at once | 🔴 High | 🔴 High | Strict versioned roadmap. MVP = text chat + memory + 3 tools. |
| **LLM cost explosion** — heavy cloud API usage | 🟡 Medium | 🟡 Medium | Local-first routing. Caching. Model routing to cheapest capable. Budget alerts. |
| **Memory quality degradation** — garbage in, garbage out | 🟡 Medium | 🔴 High | Confidence scoring. Provenance tracking. User review interface. Periodic cleanup. |
| **Plugin security** — malicious MCP server | 🟡 Medium | 🔴 High | Sandboxed execution. Manifest review. Signed plugins. Network allowlisting. |
| **Contributor complexity** — too many technologies | 🟡 Medium | 🟡 Medium | Python as primary. Clear module boundaries. Comprehensive docs. "Good first issue" tags. |
| **Model provider lock-in** — relying on one LLM | 🟢 Low | 🟡 Medium | LiteLLM abstraction. Model router. Local model fallback. |
| **Performance on low-end hardware** — heavy system | 🟡 Medium | 🟡 Medium | Tiered deployment modes. Cloud-hybrid option. Minimum viable local deployment. |
| **Data loss** — memory corruption or accidental deletion | 🟢 Low | 🔴 High | PostgreSQL WAL. Automated backups. Export/import. Audit log as recovery source. |
| **Privacy breach** — data leaked to unintended recipient | 🟢 Low | 🔴 High | Local-first. Encryption at rest. No telemetry by default. Audit logging. |
| **Burnout** — solo/small team, massive scope | 🔴 High | 🔴 High | MVP focus. Community building early. Celebrate small wins. Modular architecture enables parallel contribution. |

### 17.2 Technical Debt Strategy

| Phase | Acceptable Debt | Payoff Trigger |
|---|---|---|
| MVP | Monolithic Python, minimal tests, hardcoded configs | Before v1 release |
| v1 | Coupled modules, basic error handling, no i18n | Before v2 release |
| v2 | Service extraction happens here, comprehensive testing added | Before v3 release |
| v3+ | No new debt accepted. Refactor continuously. | — |

---

## 18. Future Evolution

### 18.1 Technology Evolution Watchlist

| Technology | Current State | Expected 2027 Impact | Preparation |
|---|---|---|---|
| **Native multimodal models** (GPT-4o Realtime, Gemini Live) | Emerging | Will replace STT→LLM→TTS pipelines for voice | Voice stack abstracted behind interface. Easy to swap pipeline for native S2S. |
| **On-device large models** (Apple Intelligence, Qualcomm AI Hub) | Early | 30B+ models running locally on consumer hardware | Ollama abstraction. Model router handles local vs cloud transparently. |
| **WebAssembly plugins** | Growing ecosystem | Secure, cross-platform plugin sandboxing | MCP transport is abstracted. WASM transport can be added without changing plugin API. |
| **Federated learning** | Research | Learn from multiple users without sharing data | Memory architecture supports federated aggregation at the embedding level. |
| **AR/VR interfaces** | Niche | Spatial computing as a new surface for JARVIS | Surfaces are thin clients. Adding a Vision Pro / Quest surface is additive. |
| **Robotics integration** | Early | Physical embodiment of JARVIS | MCP protocol works for physical actuators. Tool abstraction is agnostic to physical vs digital. |
| **AI model memory** (built-in model state) | Research | Models that natively maintain state across sessions | Our memory architecture is complementary, not competitive. Even with model-native memory, external memory provides persistence, sharing, and auditing. |

### 18.2 Architecture Evolution Path

```mermaid
graph LR
    M[Modular Monolith<br/>MVP - v1] --> S[Service-Oriented<br/>v2 - v3]
    S --> E[Event-Driven Mesh<br/>v4 - v5]
    E --> F[Federated<br/>v5+]

    M -.-> |"Extract when<br/>pain point emerges"| S
    S -.-> |"Event sourcing<br/>for audit + replay"| E
    E -.-> |"Multi-device,<br/>multi-user"| F
```

---

## 19. Roadmap

### MVP (v0.1) — "The Conversational Memory"
**Timeline:** 8 weeks | **Theme:** Prove the core loop works

| Feature | Details |
|---|---|
| Text chat interface | Web UI (Next.js) with streaming responses |
| Single LLM integration | OpenAI / Anthropic via LiteLLM |
| Basic memory | Conversation history + fact extraction to pgvector |
| 3 MCP tools | filesystem, terminal, web-search |
| Model routing | Local (Ollama) vs cloud (configurable) |
| Docker Compose deployment | One-command startup |

**What it proves:** That a persistent, memory-enhanced AI assistant is meaningfully better than a stateless chatbot.

**Non-goals:** Voice, desktop app, smart home, multi-agent, proactive suggestions.

---

### v1.0 — "The Desktop Companion"
**Timeline:** +12 weeks | **Theme:** A daily-use desktop assistant

| Feature | Details |
|---|---|
| Tauri desktop app | System tray, global hotkey (⌘+J), notification center |
| Voice conversations | LiveKit + Whisper + Piper (local-first) |
| Long-term memory | Semantic memory + episodic memory + memory search UI |
| Knowledge graph | Graphiti integration for entity/relationship tracking |
| 8 MCP tools | + github, gmail, calendar, slack, browser |
| Approval workflow | Risk classification + user approval for HIGH/CRITICAL actions |
| Preference learning | System adapts to user's communication style and preferences |
| CLI interface | `jarvis "deploy to staging"` from terminal |

**What it proves:** JARVIS is useful enough to replace parts of daily workflow. Users return daily.

---

### v2.0 — "The Intelligent Agent"
**Timeline:** +16 weeks | **Theme:** Proactive, autonomous, multi-modal

| Feature | Details |
|---|---|
| Proactive suggestions | Morning briefing, deadline reminders, contextual suggestions |
| Screen awareness | Vision model for desktop understanding (accessibility tree + screenshots) |
| Browser automation | Full Browser Use integration for web tasks |
| IDE integration | Continue.dev + MCP for coding assistance |
| Smart home | Home Assistant bridge for device control |
| Plugin marketplace | Community MCP server registry |
| Multi-step workflows | Inngest-powered scheduled and complex workflows |
| Goal management | User-defined goals with progress tracking |
| Memory consolidation | Sleep-time compute for background memory processing |
| Mobile companion (PWA) | Push notifications, quick voice, on-the-go access |

**What it proves:** JARVIS anticipates needs, operates across the full digital environment, and learns over time.

---

### v3.0 — "The Digital Twin"
**Timeline:** +20 weeks | **Theme:** Deep personalization and autonomy

| Feature | Details |
|---|---|
| User modeling | Comprehensive user model (expertise, interests, relationships, routines) |
| Emotional intelligence | Detect user mood from text/voice. Adapt tone. Never pretend emotions. |
| Autonomous task execution | Complete complex tasks with minimal supervision (bounded by approval policy) |
| Reflection and self-improvement | System evaluates its own performance and adjusts behavior |
| Multi-device sync | Seamless context handoff between desktop, mobile, and web |
| Document understanding | Ingest and understand PDFs, images, spreadsheets |
| Finance integration | Bank feeds, expense tracking, budget alerts |
| Health integration | Apple Health / Google Fit data for wellness insights |
| Advanced knowledge graph | Causal reasoning, temporal queries, "What changed since X?" |

**What it proves:** JARVIS feels like it truly knows you and can act on your behalf with judgment.

---

### v4.0 — "The Operating System"
**Timeline:** +24 weeks | **Theme:** Full multimodal OS with ecosystem

| Feature | Details |
|---|---|
| Simultaneous multimodal | Voice + vision + text operating simultaneously |
| Real-time collaboration | Share JARVIS context with team members (opt-in) |
| Advanced automation | Complex event-driven automation chains |
| Offline-capable | Full functionality with local models, no internet required |
| Enterprise features | Team deployment, RBAC, compliance, SSO |
| Custom model fine-tuning | Fine-tune local models on user's data (with consent) |
| AR/VR surface (experimental) | Vision Pro / Quest integration prototype |

---

### v5.0 — "The Ecosystem"
**Timeline:** +32 weeks | **Theme:** Platform for third-party innovation

| Feature | Details |
|---|---|
| Multi-user collaboration | Shared memory spaces, delegation between users' JARVIS instances |
| Plugin marketplace (mature) | Revenue sharing, reviews, verified publishers |
| API platform | Third-party apps can build on JARVIS's capabilities |
| Federated learning | Learn from community patterns without sharing private data |
| Robotics integration | Control physical devices via MCP (experimental) |
| Industry-specific packages | Agriculture, healthcare, legal, education skill packs |

---

## 20. Final Recommendations

### The 10 Most Important Decisions

| # | Decision | Reasoning |
|---|---|---|
| 1 | **Start with a modular monolith in Python** | Fastest path to working software. Extract services when real pain emerges, not prematurely. |
| 2 | **MCP as the universal plugin protocol** | Industry standard. 10K+ existing servers. Any language. Don't invent your own plugin system. |
| 3 | **Temporal knowledge graph (Graphiti) for memory** | Flat vector search is insufficient. Facts change. Relationships matter. Time matters. |
| 4 | **Tauri, not Electron** | A personal AI OS must be lightweight. 3MB vs 200MB. 50MB RAM vs 400MB. Users will notice. |
| 5 | **LiveKit for voice** | Don't build WebRTC infrastructure. LiveKit's Agent SDK handles the hard parts: VAD, turn-taking, barge-in, and S2S model support. |
| 6 | **Integrate, don't rebuild** | Home Assistant for smart home. Browser Use for browser automation. Continue.dev for IDE. Ollama for local models. Composio/Nango for auth. |
| 7 | **Single Cortex, not multi-agent** | Multi-agent systems are harder to debug, harder to reason about, and create more problems than they solve for a personal assistant. Use sub-agents only for sandboxed, bounded tasks. |
| 8 | **Sleep-time compute for memory** | Background processing transforms a chatbot into a learning system. Fact extraction, knowledge graph updates, and preference learning happen when the user isn't waiting. |
| 9 | **Risk-classified approval workflow** | The system must earn trust gradually. Start with approval for everything. Reduce friction as confidence builds. Never auto-approve CRITICAL actions. |
| 10 | **Ship the MVP in 8 weeks** | The biggest risk is never shipping. Text chat + memory + 3 tools + Docker Compose. That's the MVP. Everything else is a later version. |

### What NOT to Build

> [!WARNING]
> The following are explicit anti-recommendations. Resist the temptation.

| Don't Build | Why | Instead |
|---|---|---|
| Custom WebRTC infrastructure | 6+ months of work. LiveKit does it better. | Integrate LiveKit |
| Custom smart home protocol | 2000+ device integrations is years of work | Integrate Home Assistant |
| Custom browser automation engine | Browser Use + Playwright already work | Wrap Browser Use as MCP |
| Custom IDE extension from scratch | Continue.dev already exists and is MCP-native | Integrate Continue.dev |
| Custom auth/OAuth framework | Solved problem. Complex. Security-critical. | Use Composio, Nango, or Passport.js |
| Custom model serving infrastructure | Ollama and vLLM already exist | Integrate Ollama |
| Kubernetes deployment from day 1 | Wild over-engineering for personal use | Docker Compose. K8s as optional in v4+. |
| Custom vector database | pgvector is good enough. Qdrant/Milvus if you outgrow it. | Use pgvector in PostgreSQL |
| Custom workflow engine | Temporal/Inngest are battle-tested | Integrate Inngest |
| Everything in the first version | The #1 project killer | MVP in 8 weeks or die trying |

### Open Source Projects to Integrate

| Project | Role in JARVIS | License | Why |
|---|---|---|---|
| **LiveKit** | Voice infrastructure + media server | Apache 2.0 | Best open-source WebRTC. Agent SDK is production-grade. |
| **Home Assistant** | Smart home integration layer | Apache 2.0 | 2000+ device integrations. Massive community. Wyoming voice protocol. |
| **Browser Use** | Browser automation agent | MIT | LLM-native browser automation. Playwright-backed. Production-ready. |
| **Ollama** | Local model serving | MIT | Dead-simple local model management. GPU-accelerated. |
| **LiteLLM** | LLM provider abstraction | MIT | Unified API for 100+ LLM providers. Caching, rate limits, fallbacks. |
| **Graphiti (Zep)** | Temporal knowledge graph | Apache 2.0 | Best temporal memory system. Hybrid retrieval. Actively maintained. |
| **Continue.dev** | IDE integration | Apache 2.0 | Leading open-source AI coding assistant. MCP-native. Multi-IDE. |
| **Langfuse** | Observability & tracing | MIT (core) | Self-hostable. Traces, evaluations, prompt management. |
| **Inngest** | Workflow orchestration | Apache 2.0 (core) | Serverless-native. No worker infrastructure. Self-hostable. |
| **OpenWakeWord** | Wake word detection | Apache 2.0 | Local, customizable, low-resource wake word engine. |
| **Piper** | Local text-to-speech | MIT | Fast, natural-sounding, runs on CPU. Many voices. |
| **Faster-Whisper** | Local speech-to-text | MIT | CTranslate2-backed Whisper. 4x faster than OpenAI implementation. |
| **NATS** | Event bus / message broker | Apache 2.0 | Single binary. JetStream for persistence. Cloud-native. |
| **Tauri** | Desktop application framework | Apache 2.0 / MIT | Lightweight, Rust-backed, system webview. |
| **Mem0** | Memory layer (complementary) | Apache 2.0 | Drop-in memory for user-level personalization. Complements Graphiti. |

---

> [!IMPORTANT]
> ### The Single Most Important Thing
>
> **Ship the MVP.** Not the perfect system. Not the complete vision. Not v5.
>
> The architecture in this document is designed to evolve. Start with a Python FastAPI server, PostgreSQL, Redis, 3 MCP tools, and a Next.js frontend. Make it work. Make it useful. Then make it beautiful.
>
> The best architecture is the one that ships.

---

*This Architecture Design Document was prepared as a comprehensive review and redesign proposal. All technology recommendations are based on the open-source landscape as of July 2026. Every decision is replaceable. Every component is swappable. That's the point.*
