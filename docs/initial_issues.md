# Initial GitHub Issues & Sprint Plan

This document outlines the first 100 GitHub issues to bootstrap the project, organized by Epics and Sprints for **Milestone 1 (Kernel Core)** and **Milestone 2 (Memory Foundation)**.

---

## Epic 1: Event Bus & Runtime Scaffold (Sprint 1)

**Goal:** Establish the core pub/sub event system that all modules will use.

- `[Issue #1]` **chore(setup)**: Implement abstract `KernelModule` interface. (Size: S)
- `[Issue #2]` **feat(events)**: Define base `Event` Pydantic models (SystemEvent, CognitiveEvent, IOEvent). (Size: M)
- `[Issue #3]` **feat(events)**: Implement `EventBus` class using Python `asyncio.Queue` (in-memory provider). (Size: L)
- `[Issue #4]` **test(events)**: Unit tests for EventBus pub/sub routing. (Size: M)
- `[Issue #5]` **feat(events)**: Implement Dead Letter Queue for unroutable events. (Size: S)
- `[Issue #6]` **feat(events)**: Add telemetry/tracing hooks to EventBus using OpenTelemetry. (Size: M)
- `[Issue #7]` **feat(kernel)**: Implement `ModuleManager` to load and supervise `KernelModule` instances. (Size: M)
- `[Issue #8]` **test(kernel)**: Unit tests for Module lifecycle (start, stop, healthcheck). (Size: S)
- `[Issue #9]` **docs(events)**: Write developer guide for creating new Event types. (Size: S)
- `[Issue #10]` **feat(events)**: Implement Redis Pub/Sub backend for inter-process EventBus routing. (Size: L)

---

## Epic 2: Priority Scheduler & Executive Controller (Sprint 2)

**Goal:** Ensure the kernel schedules cognitive tasks fairly without blocking IO.

- `[Issue #11]` **feat(kernel)**: Implement multi-level priority queues (Critical, Interactive, Background, Idle). (Size: L)
- `[Issue #12]` **feat(kernel)**: Implement `Scheduler` loop to pull from priority queues. (Size: L)
- `[Issue #13]` **test(kernel)**: Tests to prove high-priority events preempt background tasks. (Size: M)
- `[Issue #14]` **feat(kernel)**: Implement Starvation Prevention (aging priority for old tasks). (Size: M)
- `[Issue #15]` **feat(kernel)**: Implement `ExecutiveController` to monitor wall-clock time budgets. (Size: L)
- `[Issue #16]` **test(kernel)**: Chaos tests for long-running blocking tasks in modules. (Size: M)
- `[Issue #17]` **feat(kernel)**: Implement Context Switch Engine (suspend/resume module state). (Size: XL)
- `[Issue #18]` **test(kernel)**: Tests for deep nested context switching (interrupt cascades). (Size: L)
- `[Issue #19]` **feat(kernel)**: Implement module crash boundary (isolate failing modules from kernel). (Size: M)
- `[Issue #20]` **docs(kernel)**: Document Scheduler architecture and guarantees. (Size: S)

---

## Epic 3: State Manager & WAL (Sprint 3)

**Goal:** Provide crash resilience by persisting internal kernel state.

- `[Issue #21]` **feat(kernel)**: Implement abstract State backend interfaces. (Size: S)
- `[Issue #22]` **feat(kernel)**: Implement Write-Ahead Log (WAL) writer for events. (Size: M)
- `[Issue #23]` **feat(kernel)**: Implement SQLite provider for WAL. (Size: M)
- `[Issue #24]` **feat(kernel)**: Implement Kernel Snapshot system. (Size: L)
- `[Issue #25]` **test(kernel)**: Integration tests simulating power loss and testing WAL recovery. (Size: L)
- `[Issue #26]` **feat(kernel)**: Implement WAL compaction and rotation. (Size: M)
- `[Issue #27]` **feat(kernel)**: Connect State Manager checkpoints to `ExecutiveController`. (Size: M)
- `[Issue #28]` **docs(kernel)**: Write ADR for state recovery mechanism. (Size: S)

---

## Epic 4: Working Memory (Redis) (Sprint 4)

**Goal:** Implement fast, volatile working memory for the active conversation.

- `[Issue #29]` **feat(memory)**: Define `MemoryModule` base schema and interfaces. (Size: S)
- `[Issue #30]` **feat(memory)**: Implement Working Memory provider over Redis. (Size: M)
- `[Issue #31]` **feat(memory)**: Implement token-budgeting tracker for Working Memory. (Size: M)
- `[Issue #32]` **feat(memory)**: Implement sliding-window context eviction. (Size: M)
- `[Issue #33]` **test(memory)**: Unit tests for working memory LRU policies. (Size: S)
- `[Issue #34]` **feat(memory)**: Implement EventBus listeners for Memory-related IO events. (Size: S)
- `[Issue #35]` **docs(memory)**: Document Working Memory limits and eviction strategy. (Size: S)

---

## Epic 5: Semantic & Episodic Memory (Postgres/pgvector) (Sprint 5)

**Goal:** Store factual knowledge and conversation history via vectors.

- `[Issue #36]` **feat(memory)**: Setup Alembic migrations for PostgreSQL. (Size: S)
- `[Issue #37]` **feat(memory)**: Define SQLAlchemy models for Episodic memory chunks. (Size: M)
- `[Issue #38]` **feat(memory)**: Define SQLAlchemy models for Semantic knowledge facts. (Size: M)
- `[Issue #39]` **feat(memory)**: Implement vector embedding generator abstraction. (Size: S)
- `[Issue #40]` **feat(memory)**: Implement LiteLLM embedding provider (OpenAI/Ollama). (Size: M)
- `[Issue #41]` **feat(memory)**: Implement cosine-similarity search on pgvector. (Size: L)
- `[Issue #42]` **test(memory)**: Integration tests for vector search accuracy. (Size: M)
- `[Issue #43]` **feat(memory)**: Implement metadata filtering on vector searches (e.g., date ranges). (Size: M)
- `[Issue #44]` **feat(memory)**: Implement duplicate-fact detection on semantic write. (Size: L)
- `[Issue #45]` **docs(memory)**: Document vector search schema. (Size: S)

---

## Epic 6: Knowledge Graph Memory (Neo4j) (Sprint 6)

**Goal:** Model entity relationships for complex multi-hop reasoning.

- `[Issue #46]` **feat(memory)**: Implement Neo4j driver connection and healthcheck. (Size: S)
- `[Issue #47]` **feat(memory)**: Define Knowledge Graph schema (Nodes, Edges, Properties). (Size: M)
- `[Issue #48]` **feat(memory)**: Implement Graphiti extraction abstraction. (Size: L)
- `[Issue #49]` **feat(memory)**: Implement graph traversal search endpoint. (Size: M)
- `[Issue #50]` **test(memory)**: Integration tests for multi-hop relationship queries. (Size: L)
- `[Issue #51]` **feat(memory)**: Implement temporal edge validation (start_time, end_time). (Size: M)
- `[Issue #52]` **feat(memory)**: Implement graph-to-text summarization function. (Size: M)
- `[Issue #53]` **docs(memory)**: Document Graph node constraints. (Size: S)

---

## Epic 7: LLM Service Abstraction (Sprint 7)

**Goal:** Create a robust, vendor-neutral LLM interaction layer.

- `[Issue #54]` **feat(services)**: Implement abstract `LLMProvider` interface. (Size: S)
- `[Issue #55]` **feat(services)**: Implement LiteLLM wrapper for Chat Completion. (Size: M)
- `[Issue #56]` **feat(services)**: Implement JSON schema enforcement (Structured Outputs). (Size: M)
- `[Issue #57]` **feat(services)**: Implement native Tool Calling (Functions) parsing. (Size: M)
- `[Issue #58]` **feat(services)**: Implement Ollama local fallback provider. (Size: M)
- `[Issue #59]` **test(services)**: Mock tests for LLM token usage tracking. (Size: S)
- `[Issue #60]` **feat(services)**: Implement exponential backoff and rate limit handling. (Size: M)
- `[Issue #61]` **docs(services)**: Document supported LLM models and capabilities required. (Size: S)

---

## Epic 8: Cognitive Router (Sprint 8)

**Goal:** The low-latency System 1 path that routes incoming tasks.

- `[Issue #62]` **feat(cognitive)**: Implement `CognitiveRouter` module structure. (Size: S)
- `[Issue #63]` **feat(cognitive)**: Implement fast-path intent classifier. (Size: M)
- `[Issue #64]` **feat(cognitive)**: Implement System 1 vs System 2 routing logic. (Size: L)
- `[Issue #65]` **test(cognitive)**: Unit tests verifying small tasks skip the Planner. (Size: M)
- `[Issue #66]` **feat(cognitive)**: Implement Conversational Register (tracking active topic). (Size: M)
- `[Issue #67]` **feat(cognitive)**: Implement Affective Register (detecting user sentiment). (Size: M)
- `[Issue #68]` **feat(cognitive)**: Implement attention allocation heuristic. (Size: L)

---

## Epic 9: The Planner (System 2) (Sprint 9)

**Goal:** Multi-step reasoning and goal generation.

- `[Issue #69]` **feat(cognitive)**: Implement Goal Object schema (Tree structure). (Size: S)
- `[Issue #70]` **feat(cognitive)**: Implement Plan Generator using LLM. (Size: L)
- `[Issue #71]` **feat(cognitive)**: Implement Plan Validator (dry run logic). (Size: M)
- `[Issue #72]` **feat(cognitive)**: Implement Goal Execution loop. (Size: L)
- `[Issue #73]` **test(cognitive)**: Tests for Plan repairing when a step fails. (Size: L)
- `[Issue #74]` **feat(cognitive)**: Implement Decision Engine (weighing alternatives). (Size: L)
- `[Issue #75]` **feat(cognitive)**: Connect Goal Completion to EventBus. (Size: M)

---

## Epic 10: API & CLI (Sprint 10)

**Goal:** Expose Buddy to developers and interfaces.

- `[Issue #76]` **feat(api)**: Set up FastAPI application and router layout. (Size: S)
- `[Issue #77]` **feat(api)**: Implement REST endpoint for synchronous chat. (Size: M)
- `[Issue #78]` **feat(api)**: Implement WebSocket endpoint for streaming events. (Size: L)
- `[Issue #79]` **feat(api)**: Implement REST endpoints for Memory inspection. (Size: M)
- `[Issue #80]` **test(api)**: Integration tests for API using HTTPX. (Size: M)
- `[Issue #81]` **feat(cli)**: Implement Click-based CLI entry point. (Size: S)
- `[Issue #82]` **feat(cli)**: Implement rich terminal UI for chat (`buddy chat`). (Size: M)
- `[Issue #83]` **feat(cli)**: Implement rich terminal UI for monitoring kernel logs (`buddy monitor`). (Size: M)

---

## Epic 11: MCP Plugin Integration (Sprint 11)

**Goal:** Connect Buddy to external tools using the Model Context Protocol.

- `[Issue #84]` **feat(plugins)**: Implement MCP Client abstraction. (Size: M)
- `[Issue #85]` **feat(plugins)**: Implement stdio transport for local MCP servers. (Size: M)
- `[Issue #86]` **feat(plugins)**: Implement SSE/HTTP transport for remote MCP servers. (Size: M)
- `[Issue #87]` **feat(plugins)**: Auto-discover tool schemas from MCP servers and register with LLM service. (Size: L)
- `[Issue #88]` **test(plugins)**: Integration tests against a mock MCP server. (Size: M)
- `[Issue #89]` **feat(plugins)**: Implement built-in `buddy-filesystem` plugin server. (Size: L)
- `[Issue #90]` **feat(plugins)**: Implement built-in `buddy-system` plugin server (shell exec). (Size: L)
- `[Issue #91]` **feat(plugins)**: Implement Sandbox container restrictions for built-in plugins. (Size: L)
- `[Issue #92]` **docs(plugins)**: Write tutorial on integrating custom MCP servers. (Size: S)

---

## Epic 12: Desktop & Voice Prep (Sprint 12)

**Goal:** Lay groundwork for the final consumer UI.

- `[Issue #93]` **feat(desktop)**: Scaffold Tauri React/TS frontend. (Size: M)
- `[Issue #94]` **feat(desktop)**: Implement IPC connection between Tauri Rust backend and Python Kernel. (Size: L)
- `[Issue #95]` **feat(voice)**: Implement LiveKit room connection logic. (Size: M)
- `[Issue #96]` **feat(voice)**: Implement abstract STT and TTS interfaces. (Size: S)
- `[Issue #97]` **feat(voice)**: Implement VAD (Voice Activity Detection) using Silero. (Size: M)
- `[Issue #98]` **feat(voice)**: Implement barge-in interruption handler linked to Context Switch Engine. (Size: XL)

---

## CI & Infrastructure Maintenance

- `[Issue #99]` **chore(ci)**: Configure automated PR labeler and stale issue closer. (Size: S)
- `[Issue #100]` **chore(release)**: Configure Semantic Release and automated changelog generation. (Size: M)
