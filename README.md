<div align="center">

# 🤖 Buddy OS

### The Open-Source AI Operating System

**Persistent · Voice-First · Local-First · Privacy-First**

[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12+-blue.svg)](https://python.org)
[![CI](https://img.shields.io/github/actions/workflow/status/khageshpatil/buddy-os/ci.yml?label=CI)](https://github.com/khageshpatil/buddy-os/actions)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![Discord](https://img.shields.io/badge/discord-join-7289da.svg)](#community)

*An AI that remembers. An AI that learns. An AI that earns your trust.*

[Quick Start](#-quick-start) · [Architecture](#-architecture) · [Roadmap](#-roadmap) · [Contributing](#-contributing) · [Docs](docs/)

</div>

---

## What is Buddy?

Buddy is **not** a chatbot. Not a voice assistant. Not an automation platform.

Buddy is a **persistent AI operating system** — a cognitive partner that runs locally on your machine, remembers your preferences across years, plans multi-step tasks, integrates with your tools, and proactively assists you without ever sending your data to a server you don't control.

Think of it as combining:

| Inspiration | What Buddy Takes From It |
|---|---|
| **JARVIS** | A persistent, context-aware digital companion |
| **ChatGPT / Claude** | Deep reasoning and conversation |
| **Cursor** | IDE-level code intelligence |
| **Raycast** | Instant, keyboard-driven productivity |
| **Home Assistant** | Device automation and sensor integration |
| **Apple Intelligence** | OS-level integration and privacy |

### Why Buddy Exists

Every AI assistant today has the same fundamental flaw: **it forgets you the moment the session ends.**

Buddy is different:

- **Day 1:** A capable but generic assistant
- **Week 1:** It remembers your preferences and tools
- **Month 1:** It knows your workflow and anticipates your needs
- **Year 1:** It's an extension of your cognitive capacity
- **Year 10:** It holds your institutional memory

---

## ✨ Key Features

### 🧠 Cognitive Architecture
A dual-process reasoning engine (fast + deliberate paths) with goal management, planning, and a formal decision engine — not just prompt engineering.

### 💾 Long-Term Memory
Nine types of memory (working, episodic, semantic, procedural, knowledge graph, project, preferences, relationships, reflection) with consolidation, decay, and conflict resolution.

### 🔌 MCP Plugin Ecosystem
Every tool is a [Model Context Protocol](https://modelcontextprotocol.io/) server. GitHub, Calendar, Smart Home, File System, Browser — all composable, all replaceable.

### 🎙️ Voice-First Interface
Real-time voice with barge-in support, wake word detection, and natural conversation — powered by LiveKit, Whisper, and Piper/ElevenLabs.

### 🔒 Privacy by Design
Local-first architecture. Your data stays on your machine. Cloud LLMs are optional and can be replaced with local models via Ollama.

### 🤝 Earnable Trust
Buddy doesn't start with full autonomy. Trust is earned per-domain through consistent successful actions — and lost faster than it's gained.

### ⚡ Proactive Intelligence
A background reasoning engine that monitors your goals, calendar, and environment — but only speaks when it has something genuinely useful to say. Silence is its default.

### 🖥️ Desktop-Native
Built with Tauri (Rust + TypeScript) for a lightweight, secure desktop experience. 10× lighter than Electron.

---

## 🏗️ Architecture

Buddy is built in three layers, each with its own specification:

```
┌─────────────────────────────────────────────┐
│              INTERACTION LAYER              │
│     Voice · Desktop · CLI · Web · Mobile    │
├─────────────────────────────────────────────┤
│             COGNITIVE LAYER                 │
│  Router · Planner · Decision · Attention    │
│  Memory · Learning · Personality · Trust    │
├─────────────────────────────────────────────┤
│              KERNEL LAYER                   │
│  Event Bus · Scheduler · State Manager      │
│  Interrupt Controller · Resource Manager    │
│  Execution Runtime · Plugin Runtime         │
├─────────────────────────────────────────────┤
│           INFRASTRUCTURE LAYER              │
│  PostgreSQL · Redis · Neo4j · Ollama        │
│  LiveKit · MCP · FastAPI · Tauri            │
└─────────────────────────────────────────────┘
```

### Design Documents

| Document | Description |
|---|---|
| [Architecture Design Document](docs/architecture/design-document.md) | Infrastructure, technology choices, data schemas, deployment |
| [Cognitive Architecture](docs/architecture/cognitive-architecture.md) | How Buddy thinks — reasoning, planning, learning, memory, trust |
| [Kernel Specification](docs/architecture/kernel-specification.md) | Runtime engine — scheduling, events, state, fault tolerance |

---

## 🚀 Quick Start

### Prerequisites

- Python 3.12+
- Docker & Docker Compose
- Git

### Installation

```bash
# Clone the repository
git clone https://github.com/khageshpatil/buddy-os.git
cd buddy-os

# Set up the development environment
make setup

# Start infrastructure (PostgreSQL, Redis, Neo4j)
make infra-up

# Run Buddy
make run
```

### First Conversation

```bash
# Start the CLI interface
buddy chat

> Hey Buddy, what can you do?
```

> [!NOTE]
> Buddy is in active development. See the [Roadmap](#-roadmap) for current status.

---

### Talk to Buddy (real-time voice)

Needs Python 3.11+ and Claude Code signed in on this PC (it uses your Claude plan, no API key):

```bash
pip install -e ".[realtime-voice]"     # add ,gpu for Whisper on an NVIDIA GPU
buddy talk
```

Say "Hey Buddy, ..." and talk. Real work (code, files, git, web) runs in Claude Code in the
background; Buddy asks out loud before risky commands and remembers what you tell it.
Settings: `src/buddy/voice/voice.toml`. Design: [docs/architecture/voice-layer.html](docs/architecture/voice-layer.html).

## 🧭 Philosophy

### 1. Intelligence Over Automation
Buddy should **understand** what you need, not just execute scripts. Every automation should be the *result* of reasoning, not a hardcoded rule.

### 2. Planning Over Prompting
Complex tasks require multi-step plans, not single-shot prompts. Buddy creates plans, monitors their execution, and repairs them when they fail.

### 3. Memory Over Context Stuffing
Instead of cramming everything into a prompt, Buddy maintains structured long-term memory and retrieves exactly what's relevant.

### 4. Trust Over Permission Dialogs
Buddy earns autonomy through consistent success. No "Allow/Deny" dialogs — instead, a continuous gradient from supervised to autonomous.

### 5. Silence Over Noise
An AI that interrupts you 20 times a day is worse than no AI at all. Buddy's proactive engine actively decides NOT to speak far more often than it speaks.

### 6. Local Over Cloud
Your data, your machine, your control. Cloud LLMs are supported but never required. Every capability must have a local fallback.

---

## 📍 Roadmap

| Milestone | Name | Status | Target |
|---|---|---|---|
| **M0** | Project Foundation | 🟢 In Progress | Week 1-2 |
| **M1** | Kernel Core | ⚪ Planned | Week 3-5 |
| **M2** | Memory Foundation | ⚪ Planned | Week 5-7 |
| **M3** | Cognitive Core | ⚪ Planned | Week 7-9 |
| **M4** | API & CLI | ⚪ Planned | Week 9-10 |
| **M5** | Voice Pipeline | ⚪ Planned | Week 11-13 |
| **M6** | Desktop Shell | ⚪ Planned | Week 14-16 |
| **M7** | Plugin System & MCP | ⚪ Planned | Week 17-19 |
| **M8** | Intelligence & Learning | ⚪ Planned | Week 20-23 |
| **M9** | Proactive Engine | ⚪ Planned | Week 24-26 |
| **M10** | Polish & Release | ⚪ Planned | Week 27-30 |

See [docs/roadmap.md](docs/roadmap.md) for detailed milestone breakdown.

---

## 🛠️ Tech Stack

| Component | Technology | Why |
|---|---|---|
| **Core** | Python 3.12+ | Best AI/ML ecosystem, async-native |
| **API** | FastAPI | Async, typed, auto-docs |
| **Desktop** | Tauri (Rust + TS) | 10× lighter than Electron |
| **Database** | PostgreSQL + pgvector | Relational + vector search |
| **Cache** | Redis | Working memory, pub/sub |
| **Knowledge Graph** | Neo4j + Graphiti | Temporal relationships |
| **Local LLM** | Ollama | Run any open-weight model |
| **Voice** | LiveKit + Whisper + Piper | Real-time, local-capable |
| **Plugins** | MCP (Model Context Protocol) | Industry-standard tool integration |
| **Container** | Docker Compose | One-command infrastructure |

---

## 📂 Project Structure

```
buddy-os/
├── src/buddy/              # Core Python package
│   ├── kernel/             # Runtime kernel (scheduler, events, state)
│   ├── cognitive/          # Cognitive modules (router, planner, decision)
│   ├── memory/             # Memory subsystem (episodic, semantic, procedural)
│   ├── events/             # Event bus and event types
│   ├── plugins/            # Plugin runtime and MCP host
│   ├── services/           # LLM, voice, vision services
│   └── api/                # FastAPI HTTP/WebSocket endpoints
├── apps/desktop/           # Tauri desktop application
├── plugins/                # Built-in MCP plugin servers
├── tests/                  # Unit, integration, e2e, chaos tests
├── docs/                   # Architecture, guides, ADRs, RFCs
├── docker/                 # Docker and Docker Compose configs
└── tooling/                # Scripts, benchmarks, dev utilities
```

---

## 🤝 Contributing

We welcome contributions from everyone. Buddy is designed to be an open-source project that the community builds together.

### How to Contribute

1. **Read** the [Contributing Guide](CONTRIBUTING.md)
2. **Find** an issue labeled [`good first issue`](https://github.com/khageshpatil/buddy-os/labels/good%20first%20issue) or [`help wanted`](https://github.com/khageshpatil/buddy-os/labels/help%20wanted)
3. **Fork** the repository and create a branch
4. **Submit** a pull request

### Ways to Contribute

- 🐛 Report bugs
- 💡 Suggest features
- 📝 Improve documentation
- 🔌 Build MCP plugins
- 🧠 Implement cognitive modules
- 🧪 Write tests
- 🌐 Translate documentation

See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

---

## 📖 Documentation

| Resource | Description |
|---|---|
| [Architecture](docs/architecture/) | Design documents and specifications |
| [Developer Guide](docs/developer-guide/) | Setup, project structure, testing |
| [API Reference](docs/api/) | HTTP and WebSocket API documentation |
| [Plugin SDK](docs/plugin-sdk/) | How to build MCP plugins for Buddy |
| [RFCs](docs/rfcs/) | Proposals for significant changes |
| [ADRs](docs/adr/) | Architectural Decision Records |
| [Tutorials](docs/tutorials/) | Step-by-step guides |
| [Glossary](docs/glossary.md) | Terminology and definitions |

---

## 🏛️ Governance

Buddy is currently maintained by [@khageshpatil](https://github.com/khageshpatil). As the community grows, we will adopt a formal governance model with:

- Core maintainers with merge rights
- A public RFC process for significant changes
- Community voting on major direction changes
- Transparent decision-making via ADRs

---

## 📜 License

Buddy OS is licensed under the [Apache License 2.0](LICENSE).

You are free to use, modify, and distribute this software. See the LICENSE file for details.

---

## 🙏 Acknowledgements

Buddy stands on the shoulders of incredible open-source projects and research:

- [Letta (MemGPT)](https://github.com/letta-ai/letta) — Tiered memory architecture
- [Model Context Protocol](https://modelcontextprotocol.io/) — Universal tool integration
- [LiveKit](https://livekit.io/) — Real-time voice infrastructure
- [Ollama](https://ollama.ai/) — Local model runtime
- [Graphiti](https://github.com/getzep/graphiti) — Temporal knowledge graphs
- [FastAPI](https://fastapi.tiangolo.com/) — Modern Python API framework
- [Tauri](https://tauri.app/) — Lightweight desktop framework

### Research Influences

- Kahneman — Dual-process theory (System 1 / System 2)
- Baars — Global Workspace Theory (attention model)
- SOAR, ACT-R, LIDA — Cognitive architectures
- Anthropic — Constitutional AI and safety research
- DeepMind — Planning and reasoning research

---

<div align="center">

**Buddy is built for the long term.**

*Not just an AI you use — an AI that grows with you.*

[Get Started](#-quick-start) · [Read the Docs](docs/) · [Join the Community](#community)

</div>
