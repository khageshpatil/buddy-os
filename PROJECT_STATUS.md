# Buddy OS — Project Status

**Last Updated:** 2026-07-30  
**Current Milestone:** Milestone 10 — Persistent Memory (SQLite)  
**Status:** Milestones 1–9 COMPLETE ✅  

---

## Completed

### Milestone 0: Project Foundation ✅
- Monorepo structure, CI/CD, Docker Compose, Makefile, docs

### Milestone 1: Kernel Core ✅
- `buddy.config` — Typed settings via pydantic-settings (9 tests)
- `buddy.logging` — structlog with JSON/console output
- `buddy.kernel.errors` — Exception hierarchy + Memory exception subclasses
- `buddy.events.types` — Event model, 41 EventTypes, 4 Priority levels (21 tests)
- `buddy.events.bus` — InMemoryEventBus with pub/sub, DLQ, backpressure (16 tests)
- `buddy.kernel.module` — KernelModule protocol, lifecycle state machine, supervisor (28 tests)
- `buddy.kernel.scheduler` — Multi-level priority queue with aging, deadline promotion (22 tests)
- `buddy.kernel.state` — State Manager with WAL-based crash recovery (21 tests)
- `buddy.kernel.executive` — Executive Controller with 5-phase boot, event loop, module registry, shutdown (24 tests)
- Integration tests — End-to-end event chain verification (8 tests)

### Milestone 2: Memory Engine ✅
- `buddy.memory.types` — Data models for 9 memory types (`Turn`, `Episode`, `Fact`, `SearchQuery`, `SearchResult`)
- `buddy.memory.working` — Working Memory engine with token budget limit, turn buffer, auto-eviction, scratchpad KV (6 tests)
- `buddy.memory.episodic` — Episodic Memory engine storing timestamped episodes, tag filtering, similarity search (5 tests)
- `buddy.memory.semantic` — Semantic Memory engine storing structured facts with contradiction resolution (5 tests)
- `buddy.memory.context` — Context Assembler & Budget Allocator for prompt context window packing (3 tests)
- `buddy.memory.arbiter` — Unified MemoryArbiter facade unifying Working, Episodic, and Semantic memory (5 tests)

### Milestone 3: Cognitive Engine & Router ✅
- `buddy.cognitive.types` — Core data models: `RoutingDecision`, `IntentCategory`, `RiskLevel`, `ComplexitySignals`, `Goal`, `GoalStatus`, `GoalTier`, `PlanStep`, `Plan`, `CognitiveContext` (15 tests)
- `buddy.cognitive.router` — CognitiveRouter: LLM-free pattern triage <50ms, 5-stage routing, risk-first guards (27 tests)
- `buddy.cognitive.planner` — Planner: goal creation, 6 plan templates, step lifecycle (advance/fail/skip) (19 tests)
- `buddy.cognitive.executor` — Executor: tool registry, built-in memory.search, sequential execution, approval gates (13 tests)

### Milestone 4: LLM Integration ✅
- `buddy.cognitive.llm` — LiteLLM client: Ollama→OpenAI→Anthropic fallback, FAST/STANDARD/CAPABLE tiers, exponential retry, provider health tracking, streaming, graceful degradation (16 tests)
- `buddy.cognitive.prompt` — PromptBuilder: Buddy persona system prompt, working memory history, retrieved memory injection, goal/plan context, planning & classification prompt builders (13 tests)
- `buddy.cognitive.engine` — CognitiveEngine: top-level orchestrator wiring Router→Planner→LLM→Executor, Fast/Deliberate/Clarify paths, LLM intent classification, LLM plan generation, approval gate surfacing (18 tests)

### Milestone 5: API Layer ✅
- `buddy.api.schemas` — Pydantic request/response models for all endpoints (ChatRequest/Response, MemorySearch, Goals, Health, Approval, StreamChunk)
- `buddy.api.dependencies` — FastAPI DI singletons: Settings, MemoryArbiter, LLMClient, CognitiveEngine (lru_cache process-scoped)
- `buddy.api.middleware` — RequestIDMiddleware, RequestLoggingMiddleware, TimingMiddleware, CORSMiddleware
- `buddy.api.routes.chat` — POST /v1/chat (sync), POST /v1/chat/stream (SSE), POST /v1/chat/approve (approval gate)
- `buddy.api.routes.memory` — GET /v1/memory/search, POST /v1/memory/turns, GET /v1/memory/episodes, GET /v1/memory/facts
- `buddy.api.routes.goals` — GET /v1/goals, GET /v1/goals/{id}, GET /v1/goals/{id}/plan
- `buddy.api.routes.health` — GET /v1/health (component breakdown), GET /v1/version
- `buddy.api.app` — FastAPI app factory with lifespan, OpenAPI docs, full route wiring (30 integration tests)

### Milestone 6: CLI & Interactive Demo ✅
- `buddy.cli` — Click/Rich CLI: `buddy chat` (REPL), `buddy api` (Uvicorn launcher), `buddy status`, `buddy memory search`
- `demo.py` — Full system verification: Kernel boot, Memory indexing, Cognitive Engine System 1/2 routing
- Windows UTF-8 stdout fix + `python -X utf8` compatibility

### Milestone 7: Plugin System & Tool Dispatch ✅
- `buddy.plugins.types` — ToolDefinition (JSON Schema export), ToolCall, ToolResult, ToolStatus, ToolParameter
- `buddy.plugins.registry` — PluginRegistry: register/decorator/lookup/dispatch with error containment
- `buddy.plugins.builtins.filesystem` — FilesystemPlugin: 5 tools (read/write/list/exists/delete), 1 MB cap, data_dir sandbox
- `buddy.plugins.builtins.system` — SystemPlugin: 2 tools (run with allowlist enforcement, env with secret blocking)
- `buddy.plugins.builtins.memory_tools` — MemoryPlugin: 3 tools (search, record_fact, summary)
- `buddy.plugins.host` — PluginHost: create_default() factory wiring all 10 built-in tools, OpenAI schema export
- `buddy.cognitive.executor` — Wired Executor → PluginHost real dispatch (replaces stubs), backward-compat legacy handlers kept
- 37 new plugin unit tests; 353 total passing

### Milestone 8: Embedding & Semantic Search ✅
- `buddy.services.embedding` — EmbeddingService: Ollama→OpenAI→hash-fallback chain, unit-normalised float32, batch encoding, lru_cache process singleton (8 tests)
- `buddy.memory.vector_store` — VectorStore: numpy cosine similarity, pre-allocated doubling matrix, thread-safe, argpartition top-k, overwrite/remove/clear (11 tests)
- `buddy.memory.episodic` — Vector search: cosine (80%) + importance (20%) blend; hash-indexed on save/load; keyword fallback when store empty
- `buddy.memory.semantic` — Hybrid search: keyword (60%) + vector (30%) + confidence (10%); hash-indexed on add/load; contradiction resolution preserved
- 19 new tests (embedding + vector store); 372 total passing

### Milestone 9: Voice Pipeline (STT/TTS) ✅
- `buddy.services.stt` — Local Whisper, OpenAI Whisper, and Deepgram fallback chain; provider health tracking; per-request language hints.
- `buddy.services.tts` — Piper, ElevenLabs, and system fallback chain; WAV output; safe SSML-to-text support for providers without native SSML.
- `buddy.services.vad` — Energy-based speech start/end detection and PCM utterance segmentation.
- `buddy.api.routes.voice` — Audio transcription and synthesis endpoints plus a VAD-driven WebSocket conversation protocol at `/v1/voice/stream`.
- `buddy.cli` — `buddy voice` microphone loop, device selection/listing, VAD capture, and optional playback.
- 11 new voice tests (STT, TTS/SSML, VAD, REST, and WebSocket); 376 total passing.

---

## Test Metrics

| Suite | Tests | Status |
|---|---|---|
| `tests/unit/test_config.py` | 9 | ✅ |
| `tests/unit/events/test_types.py` | 21 | ✅ |
| `tests/unit/events/test_bus.py` | 16 | ✅ |
| `tests/unit/kernel/test_module.py` | 28 | ✅ |
| `tests/unit/kernel/test_scheduler.py` | 22 | ✅ |
| `tests/unit/kernel/test_state.py` | 21 | ✅ |
| `tests/unit/kernel/test_executive.py` | 24 | ✅ |
| `tests/integration/test_kernel_integration.py` | 8 | ✅ |
| `tests/unit/memory/test_working.py` | 6 | ✅ |
| `tests/unit/memory/test_episodic.py` | 5 | ✅ |
| `tests/unit/memory/test_semantic.py` | 5 | ✅ |
| `tests/unit/memory/test_context.py` | 3 | ✅ |
| `tests/unit/memory/test_arbiter.py` | 5 | ✅ |
| `tests/unit/cognitive/test_types.py` | 15 | ✅ |
| `tests/unit/cognitive/test_router.py` | 27 | ✅ |
| `tests/unit/cognitive/test_planner.py` | 19 | ✅ |
| `tests/unit/cognitive/test_executor.py` | 13 | ✅ |
| `tests/unit/cognitive/test_llm.py` | 16 | ✅ |
| `tests/unit/cognitive/test_prompt.py` | 13 | ✅ |
| `tests/unit/cognitive/test_engine.py` | 18 | ✅ |
| `tests/integration/test_api.py` | 33 | ✅ |
| `tests/unit/plugins/test_plugins.py` | 37 | ✅ |
| `tests/unit/memory/test_vector_store.py` | 11 | ✅ |
| `tests/unit/services/test_embedding.py` | 8 | ✅ |
| `tests/unit/services/test_stt.py` | 3 | ✅ |
| `tests/unit/services/test_tts.py` | 3 | ✅ |
| `tests/unit/services/test_vad.py` | 3 | ✅ |
| **Total** | **376** | **All passing** |

---

## Upcoming Milestones

### Milestone 9b: Real-Time Voice Layer (`buddy talk`) ✅
*Say "Hey Buddy", talk, and hear the answer; real work runs in Claude Code in the background.*
- `buddy.voice` — Pipecat 1.18 pipeline: mic gate, streaming Moonshine STT, wake phrase + Smart Turn v3,
  Pocket TTS with silence trimming, WASAPI output, ASCII-art terminal face (`ui.py`)
- `buddy.voice.brain` — voice brain on Claude Haiku 5.5 through Claude Code (Claude Agent SDK, Claude login,
  no API key); tools: start_task, task_status, cancel_task, answer_approval, open_target, remember, recall
- `buddy.voice.worker` — background Claude Code tasks (Opus 5.5) with spoken approvals for shell commands
- `buddy.voice.memory` — Buddy OS MemoryArbiter persisted under `data/memory`: facts in the prompt at start,
  conversations archived as searchable episodes
- `buddy talk` CLI command; extras `realtime-voice` and `gpu`
- Measured reply start ~2.7 s (from ~3.5 s); design and measurements in `docs/architecture/voice-layer.html`
- 14 new voice tests (+4 live tests behind `BUDDY_LIVE_TESTS=1`)

### Milestone 10: Persistent Memory (SQLite) 🔄 ACTIVE
*Buddy remembers you across restarts — facts, preferences, conversation history.*
- `buddy.memory.store` — SQLite adapter (aiosqlite): schema, migrations, connection pooling
- `buddy.memory.episodic` — Persist/load episodes to `~/.buddy/memory.db`
- `buddy.memory.semantic` — Persist/load facts; vector index serialized to SQLite BLOB
- `buddy.memory.working` — Session log persisted; last N turns reloaded on startup
- `buddy.cli` — `buddy memory stats` (fact count, episode count, DB size)
- **Deliverable:** Restart Buddy, say "What do you know about me?" — it remembers.

### Milestone 11: Automation Plugin Suite 🔜
*Buddy can control the computer and the web.*
- Web Search plugin (DuckDuckGo/Brave API)
- Browser Automation plugin (Playwright)
- Code Execution plugin (Python/PowerShell sandboxed runner)
- System Control plugin (Windows: volume, open apps, sleep/lock)
- Note-taking plugin (Obsidian Markdown vault)
- Trust policy engine: auto-approve reads, confirm writes/execs

### Milestone 12: Email & Calendar Integration 🔜
*Buddy reads your inbox and owns your schedule.*
- Email plugin (Gmail OAuth2 + Outlook MS Graph)
- Calendar plugin (Google Calendar + Outlook Calendar)
- Contact/meeting facts extracted to Semantic Memory automatically

### Milestone 13: Intelligence & Learning Engine 🔜
*Buddy gets smarter about you over time without being asked.*
- Background memory consolidation loop (idle-time extraction)
- Implicit preference learner (working style, tools, schedule patterns)
- Procedural workflow learner (detect & suggest automation for repeated sequences)

### Milestone 14: Proactive Engine & Trust Model 🔜
*Buddy acts independently at the right time.*
- Per-domain trust tiers: OBSERVE → SUGGEST → AUTO → DELEGATE
- Background proactive scanner (calendar deadlines, watched topics)
- SSE notification stream for proactive alerts

### Milestone 15: Tauri Desktop App 🔜
*Native Windows application — the primary consumer interface.*
- Tauri 2.0 shell + React/TypeScript chat UI
- System tray icon, global hotkey (`Ctrl+Shift+B`)
- Memory viewer, plugin manager, settings panel

### Milestone 16: Wake Word Activation 🔜 (partly delivered: `buddy talk` wake phrase, see 9b)
*True always-on "Hey Buddy" activation.*
- OpenWakeWord integration (local, zero-cloud)
- Background mic monitor with near-zero CPU

### Milestone 17: V1 Release Polish 🔜
*Production stability for public v1.0 on Windows.*
- Chaos testing, latency tuning (<500ms first-token local)
- Windows installer (.exe), auto-update, full docs

---

## Architecture Documents

- [Roadmap](docs/roadmap.md)
- [Design Document](docs/architecture/design-document.md)
- [Cognitive Architecture](docs/architecture/cognitive-architecture.md)
- [Kernel Specification](docs/architecture/kernel-specification.md)
- [ADR-001: Python Primary Language](docs/adr/001-python-primary-language.md)
