# Buddy OS — Roadmap & Milestones

This document defines the strategic roadmap for Buddy OS, broken down into independently shippable milestones.
Every milestone must leave the `main` branch in a fully working, tested, production-ready state.

> **Architecture Decision Log** — July 2026 review:
> - **Primary use-case:** Voice-first Jarvis-like personal AI OS (automation + self-improvement)
> - **Platform:** Windows primary
> - **Local-first:** Ollama (qwen2.5:3b) as primary LLM; cloud (OpenAI/Anthropic) as fallback
> - **Persistence:** SQLite (zero-setup, single file on disk) — no Docker required
> - **UI progression:** CLI now → Tauri desktop app later
> - **Autonomy:** Trust-based; low-risk actions auto-execute, high-risk require approval
> - **Wake-word:** Push-to-talk now, wake-word activation in a later milestone

---

## Phase 1: Core Systems ✅ COMPLETE

### Milestone 0: Project Foundation ✅
*Goal: Establish elite open-source repository structure and infrastructure scaffolding.*
- ✅ Monorepo structure, CI/CD, Docker Compose, Makefile, docs
- ✅ Architecture specifications (Kernel, Cognitive, Infrastructure)

### Milestone 1: Kernel Core ✅
*Goal: Build the event-driven runtime engine.*
- ✅ `buddy.events` — Event bus with pub/sub and dead-letter queue (16 tests)
- ✅ `buddy.kernel.scheduler` — Multi-level priority queue with aging (22 tests)
- ✅ `buddy.kernel.state` — State manager with WAL-based crash recovery (21 tests)
- ✅ `buddy.kernel.module` — Module lifecycle manager and supervisor (28 tests)
- ✅ `buddy.kernel.executive` — 5-phase boot, event loop, module registry (24 tests)

### Milestone 2: Memory Foundation ✅
*Goal: Implement the in-process memory engines.*
- ✅ `buddy.memory.working` — Token-budget working memory with auto-eviction (6 tests)
- ✅ `buddy.memory.episodic` — Timestamped episodes, tag filtering, similarity search (5 tests)
- ✅ `buddy.memory.semantic` — Structured facts with contradiction resolution (5 tests)
- ✅ `buddy.memory.context` — Context Assembler & Budget Allocator (3 tests)
- ✅ `buddy.memory.arbiter` — Unified MemoryArbiter facade (5 tests)

### Milestone 3: Cognitive Engine & Router ✅
*Goal: Implement the dual-process reasoning engine.*
- ✅ `buddy.cognitive.router` — Pattern triage <50ms, 5-stage routing, risk-first guards (27 tests)
- ✅ `buddy.cognitive.planner` — Goal creation, 6 plan templates, step lifecycle (19 tests)
- ✅ `buddy.cognitive.executor` — Tool registry, sequential execution, approval gates (13 tests)

### Milestone 4: LLM Integration ✅
*Goal: Wire real language models into the cognitive engine.*
- ✅ `buddy.cognitive.llm` — LiteLLM: Ollama→OpenAI→Anthropic fallback, 3 tiers, streaming (17 tests)
- ✅ `buddy.cognitive.prompt` — PromptBuilder: persona, memory injection, RAG context (13 tests)
- ✅ `buddy.cognitive.engine` — Top-level orchestrator: Fast/Deliberate/Clarify paths (18 tests)

---

## Phase 2: Interface & Tools ✅ COMPLETE

### Milestone 5: API Layer ✅
*Goal: Make Buddy accessible over HTTP.*
- ✅ `buddy.api` — FastAPI: chat, memory, goals, health endpoints (33 integration tests)
- ✅ `buddy.api.middleware` — RequestID, logging, timing, CORS

### Milestone 6: CLI & Interactive Demo ✅
*Goal: Make Buddy usable from the terminal.*
- ✅ `buddy.cli` — `buddy chat` REPL, `buddy api`, `buddy status`, `buddy memory search`
- ✅ Windows UTF-8 compatibility

### Milestone 7: Plugin System & Tool Dispatch ✅
*Goal: Allow Buddy to interact with the local environment.*
- ✅ `buddy.plugins` — Registry, PluginHost, 10 built-in tools (37 tests)
- ✅ FilesystemPlugin (read/write/list/exists/delete)
- ✅ SystemPlugin (run with allowlist, env with secret blocking)
- ✅ MemoryPlugin (search, record_fact, summary)

### Milestone 8: Embedding & Semantic Search ✅
*Goal: Move from keyword to vector-based memory retrieval.*
- ✅ `buddy.services.embedding` — Ollama→OpenAI→hash-fallback chain (8 tests)
- ✅ `buddy.memory.vector_store` — numpy cosine similarity store (11 tests)
- ✅ Hybrid search wired into Episodic & Semantic engines

### Milestone 9: Voice Pipeline ✅
*Goal: Real-time voice interaction.*
- ✅ `buddy.services.stt` — Whisper (local) → OpenAI Whisper → Deepgram fallback
- ✅ `buddy.services.tts` — Piper (local) → OpenAI TTS → ElevenLabs fallback
- ✅ `buddy.services.vad` — Energy-based VAD for speech segmentation
- ✅ `buddy.api.routes.voice` — REST transcribe/speak + WebSocket `/v1/voice/stream`
- ✅ `buddy.cli` — `buddy voice` push-to-talk microphone loop (11 tests)

**Total: 376 tests passing**

---

## Phase 3: Persistence & Autonomy (Current Focus)

### Milestone 9b: Real-Time Voice Layer ✅
*`buddy talk`: streaming local speech, "Hey Buddy" wake phrase, Claude through Claude Code, background Claude Code tasks, Buddy OS memory. See `docs/architecture/voice-layer.html`.*

### Milestone 10: Persistent Memory (SQLite) 🔄 NEXT
*Goal: Memory survives restarts. Buddy remembers you across sessions — facts, preferences, conversation history.*

**Why:** This is the foundation for everything that follows. Learning, proactive behaviour, and trust all depend on a persistent knowledge base. SQLite is zero-setup, single-file, Windows-native.

- `buddy.memory.store` — SQLite adapter (aiosqlite): schema management, migrations, connection pooling
- `buddy.memory.episodic` — Persist/load episodes to `~/.buddy/memory.db`
- `buddy.memory.semantic` — Persist/load facts and preferences; full-text + vector index
- `buddy.memory.vector_store` — Serialize/deserialize numpy index to SQLite BLOB
- `buddy.memory.working` — Session log persisted; last N turns reloaded on startup
- `buddy.cli` — `buddy memory stats` command (fact count, episode count, DB size)
- **Deliverable:** Restart Buddy, say "What do you know about me?" — it remembers everything.

---

### Milestone 11: Automation Plugin Suite 🔜
*Goal: Buddy can control the computer and the web.*

**Scope (priority order):**
1. **Web Search** — DuckDuckGo/Brave Search API plugin; Buddy can answer "what happened today?"
2. **Browser Automation** — Playwright plugin: open URL, click, fill form, extract text
3. **Code Execution** — Sandboxed Python/PowerShell runner with output capture and timeout
4. **System Control** — Windows-specific: adjust volume, open/close apps, sleep/shutdown/lock
5. **Note-taking** — Obsidian vault reader/writer (Markdown files via FilesystemPlugin extension)

- `buddy.plugins.builtins.web_search` — Search + fetch URL content
- `buddy.plugins.builtins.browser` — Playwright-backed browser agent
- `buddy.plugins.builtins.code_runner` — Isolated exec with resource limits
- `buddy.plugins.builtins.system_control` — Windows COM/WinAPI automation
- Trust policy engine: map each tool to a trust tier (read=auto, write=confirm, exec=confirm)
- **Deliverable:** "Buddy, search for the latest Python 3.13 release notes and open the changelog in my browser."

---

### Milestone 12: Email & Calendar Integration 🔜
*Goal: Buddy reads your inbox and owns your schedule.*

- `buddy.plugins.builtins.email` — Gmail (OAuth2 IMAP/SMTP) + Outlook (MS Graph API)
  - Read inbox, search emails, draft reply, send (with approval gate)
- `buddy.plugins.builtins.calendar` — Google Calendar + Outlook Calendar via MS Graph
  - Read events, create/update events, set reminders
- Semantic memory integration: contacts, recurring meetings, and preferences extracted automatically
- **Deliverable:** "Buddy, what meetings do I have tomorrow and do I have any unread emails from the team?"

---

### Milestone 13: Intelligence & Learning Engine 🔜
*Goal: Buddy gets smarter about you over time without being asked.*

- `buddy.cognitive.consolidator` — Background consolidation loop (runs on idle / scheduled)
  - Extract facts from conversation history → write to SemanticMemoryEngine
  - Detect contradictions, update confidence scores
- `buddy.cognitive.preference_learner` — Implicit preference extraction
  - Detect patterns: "user always prefers dark mode", "user codes in Python", "user works 9-6 IST"
  - Write preference facts with source attribution
- `buddy.cognitive.workflow_learner` — Procedural workflow detection
  - Recognize repeated command sequences → suggest automation
- `buddy.kernel.scheduler` — Idle-time background task scheduling
- **Deliverable:** After a week of use, Buddy can accurately describe your working style, preferences, and daily patterns without ever being explicitly told.

---

### Milestone 14: Proactive Engine & Trust Model 🔜
*Goal: Buddy acts independently at the right time without being asked.*

- `buddy.cognitive.trust` — Per-domain trust tier model
  - `OBSERVE` → `SUGGEST` → `AUTO` → `DELEGATE`
  - Trust tiers per tool category, user-configurable
- `buddy.cognitive.proactive` — Background scanner (runs on schedule)
  - Calendar awareness: detect upcoming deadlines, meeting prep
  - World model awareness: monitor watched topics via web search
  - Generates suggestions when confidence > threshold
- `buddy.api.routes.proactive` — Server-Sent Events stream for proactive notifications
- `buddy.cli` — Notification display in terminal
- **Deliverable:** "Good morning — you have a standup in 20 mins. I've pulled the last sprint's completed tasks and drafted a summary. Want me to send it to the team?"

---

## Phase 4: Desktop Shell (Months 10-12)

### Milestone 15: Tauri Desktop App 🔜
*Goal: Native Windows application — the primary consumer interface.*

- `apps/desktop` — Tauri 2.0 shell (Rust backend)
- `apps/desktop/src` — React + TypeScript frontend
  - Chat panel with voice push-to-talk button
  - Memory viewer (timeline, facts, preferences)
  - Plugin manager (enable/disable, trust tiers)
  - Settings (model selection, voice config, API keys)
- System tray icon — Buddy status indicator, quick commands
- Global hotkey — `Ctrl+Shift+B` to open/focus Buddy
- Auto-start on Windows login
- **Deliverable:** A native .exe installer. Install it, it starts in the tray, press the hotkey, talk to Buddy.

### Milestone 16: Wake Word Activation 🔜 (wake phrase shipped in 9b)
*Goal: True always-on "Hey Buddy" activation.*

- `buddy.services.wakeword` — OpenWakeWord (local, no cloud) integration
- Background mic monitor process with near-zero CPU usage
- Configurable wake phrase
- Seamless handoff: wake → VAD → STT → response → TTS
- **Deliverable:** Say "Hey Buddy" from across the room; it responds.

### Milestone 17: V1 Release Polish 🔜
*Goal: Production stability for public v1.0 release on Windows.*

- End-to-end chaos testing + recovery scenarios
- Latency profiling (target: <500ms first-token for local model)
- Full documentation (user guide, plugin authoring guide, API reference)
- Windows installer (.exe via NSIS or WiX), auto-update
- **Deliverable:** Buddy OS v1.0 — public release.

---

## Summary

| Phase | Milestones | Status |
|---|---|---|
| **Phase 1: Core Systems** | M0–M4 | ✅ Complete |
| **Phase 2: Interface & Tools** | M5–M9 | ✅ Complete |
| **Phase 3: Persistence & Autonomy** | M10–M14 | 🔄 In Progress |
| **Phase 4: Desktop Shell** | M15–M17 | 🔜 Upcoming |

**Current focus: Milestone 10 — Persistent Memory (SQLite)**
