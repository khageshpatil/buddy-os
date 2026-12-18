# ADR-001: Python as the Primary Runtime Language

**Status:** Accepted  
**Date:** 2026-07

## Context

Buddy requires a language for implementing the core runtime kernel, cognitive engine, memory subsystems, API layer, and plugin runtime. The language choice affects ecosystem access, contributor base, AI/ML library compatibility, async support, and long-term maintainability.

Candidates considered:
- Python 3.12+
- TypeScript (Node.js)
- Rust
- Go

## Decision

**Python 3.12+** is the primary runtime language for all backend components.

## Reasoning

1. **AI/ML Ecosystem:** Python has the deepest, widest AI/ML library ecosystem. LiteLLM, LangChain, Graphiti, Whisper, Piper — all first-class Python.
2. **Async Support:** Python's `asyncio` and `anyio` provide production-grade async concurrency sufficient for Buddy's event-driven architecture.
3. **Contributor Pool:** Python has the largest developer community, maximizing open-source contribution potential.
4. **Pydantic v2:** Provides Rust-speed validation with Python ergonomics — ideal for the event schemas and configuration system.
5. **FastAPI:** The most productive async web framework for typed, documented APIs.

## Trade-offs

- **Performance:** Python is slower than Rust or Go for CPU-bound work. Mitigated by: LLM latency dominates all timing budgets; Rust is used for the Tauri desktop shell; critical hot paths can be offloaded to async or compiled extensions if needed.
- **GIL:** The GIL limits true parallelism for CPU work. Python's async model handles IO concurrency adequately for Buddy's architecture.

## Consequences

- All `src/buddy/` packages are Python 3.12+.
- All public interfaces use type hints and are validated by MyPy strict mode.
- The Tauri desktop application (Rust + TypeScript) is the one exception.
