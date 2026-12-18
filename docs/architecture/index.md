# Architecture Overview

Buddy is built in four layers, each defined by its own specification document.

## Layer Model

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

## Specification Documents

| Document | Describes |
|---|---|
| [Real-time voice layer](voice-layer.html) | `buddy talk`: HLD and LLD, latency, measurements |
| [Design Document](design-document.md) | Infrastructure, technology choices, data schemas, deployment |
| [Cognitive Architecture](cognitive-architecture.md) | How Buddy thinks — reasoning, planning, learning, memory, trust |
| [Kernel Specification](kernel-specification.md) | Runtime engine — scheduling, events, state, fault tolerance |

## Core Design Principles

1. **Intelligence Over Automation** — Buddy reasons, not scripts.
2. **Memory Over Context Stuffing** — Structured long-term memory beats prompt padding.
3. **Planning Over Prompting** — Complex tasks need plans, not single-shot prompts.
4. **Trust Over Permission Dialogs** — Autonomy is earned incrementally per domain.
5. **Silence Over Noise** — The proactive engine defaults to NOT interrupting.
6. **Local Over Cloud** — Your data stays on your machine.
