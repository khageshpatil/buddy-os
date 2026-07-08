# Buddy OS — Roadmap & Milestones

This document defines the strategic roadmap for Buddy OS, broken down into independently shippable milestones. Every milestone must leave the `main` branch in a fully working, production-ready state.

## Phase 1: Core Systems (Months 1-3)

### Milestone 0: Project Foundation (Current)
*Goal: Establish elite open-source repository structure and infrastructure scaffolding.*
- ✅ Monorepo structure setup
- ✅ Architecture specifications (Kernel, Cognitive, Infrastructure)
- ✅ CI/CD, linting, formatting, type checking configured
- ✅ Docker Compose infrastructure (Postgres, Redis, Neo4j)
- ✅ Project management (Issues, Epics, Milestones)

### Milestone 1: Kernel Core
*Goal: Build the event-driven runtime engine without cognitive logic.*
- `src/buddy/events`: Event bus with pub/sub and dead-letter queue
- `src/buddy/kernel`: Multi-level priority queue scheduler
- `src/buddy/kernel`: State manager with WAL (Write-Ahead Log)
- `src/buddy/kernel`: Module lifecycle manager and supervisor tree
- **Deliverable:** A runnable kernel that accepts dummy events and schedules dummy modules.

### Milestone 2: Memory Foundation
*Goal: Implement the structural database interfaces for all memory types.*
- `src/buddy/memory`: Redis backend for Working Memory
- `src/buddy/memory`: Postgres (pgvector) backend for Semantic/Episodic memory
- `src/buddy/memory`: Neo4j (Graphiti) backend for Knowledge Graph
- **Deliverable:** Memory service module that can write, retrieve, and search across three distinct databases via the Event Bus.

### Milestone 3: Cognitive Core
*Goal: Implement the dual-process reasoning engine.*
- `src/buddy/cognitive`: The Cognitive Router (Fast vs Deliberate path)
- `src/buddy/cognitive`: Context Assembly engine (token budget aware)
- `src/buddy/cognitive`: The Planner (generate, validate, monitor)
- `src/buddy/services`: LLM abstraction layer (LiteLLM integration)
- **Deliverable:** Buddy can receive a text event, assemble context from memory, query an LLM, and emit a response event.

## Phase 2: Interface & Tools (Months 4-6)

### Milestone 4: API & CLI
*Goal: Make Buddy usable by developers.*
- `src/buddy/api`: FastAPI HTTP and WebSocket endpoints
- `buddy.cli`: Interactive command-line interface for chatting with the kernel
- **Deliverable:** A developer can start Buddy in terminal and chat with it locally.

### Milestone 5: MCP Plugin System
*Goal: Allow Buddy to interact with the world.*
- `src/buddy/plugins`: MCP Client Host implementation
- `src/buddy/plugins`: Sandbox and resource limits for plugins
- `plugins/buddy-filesystem`: Built-in MCP server for local file access
- `plugins/buddy-system`: Built-in MCP server for OS commands
- **Deliverable:** Buddy can read local files and execute safe commands to answer questions.

### Milestone 6: Voice Pipeline
*Goal: Real-time, interruptible voice interactions.*
- `src/buddy/services`: LiveKit integration
- `src/buddy/services`: Local VAD (Voice Activity Detection)
- `src/buddy/services`: STT (Whisper) and TTS (Piper/ElevenLabs)
- **Deliverable:** A user can talk to Buddy via microphone, and Buddy responds with synthesized voice. Barge-in (interrupting Buddy) works perfectly.

## Phase 3: Autonomy & UI (Months 7-9)

### Milestone 7: Desktop Shell (Tauri)
*Goal: The primary consumer interface.*
- `apps/desktop`: Tauri application shell (Rust backend)
- `apps/desktop`: React/TypeScript frontend (chat UI, settings, memory viewer)
- `apps/desktop`: System tray integration and global hotkey support
- **Deliverable:** A native macOS/Windows application that connects to the local Buddy Kernel.

### Milestone 8: Intelligence & Learning
*Goal: Implement the background learning loops.*
- `src/buddy/cognitive`: Background memory consolidation (sleep-time compute)
- `src/buddy/cognitive`: Implicit preference learning
- `src/buddy/cognitive`: Procedural workflow learning
- **Deliverable:** Buddy automatically extracts facts from daily conversations and saves them to semantic memory during idle time.

### Milestone 9: Proactive Engine & Trust
*Goal: Buddy acts independently based on earned trust.*
- `src/buddy/cognitive`: Trust model (per-domain autonomy tiers)
- `src/buddy/cognitive`: Background proactive scanner (calendar, world model)
- **Deliverable:** Buddy can proactively remind the user of deadlines or offer to prepare for upcoming meetings without being prompted.

### Milestone 10: V1 Release Polish
*Goal: Production stability for public v1.0 release.*
- End-to-end chaos testing
- Performance tuning (latency reduction)
- Documentation completeness
- Installer generation (.dmg, .exe, .deb)
- **Deliverable:** Buddy OS v1.0 Launch.
