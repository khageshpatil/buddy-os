# ADR Index — Architectural Decision Records

This directory contains all Architectural Decision Records (ADRs) for Buddy OS.

ADRs document significant decisions made during the project's lifetime.
Every major architectural choice must have an ADR.

## Format

ADRs follow the [MADR format](https://adr.github.io/madr/):

```
docs/adr/NNN-short-title.md
```

Each ADR contains:
- **Status:** Proposed | Accepted | Deprecated | Superseded
- **Context:** The problem and forces at play
- **Decision:** What was decided
- **Consequences:** What happens as a result

## Records

| # | Title | Status |
|---|---|---|
| ADR-001 | Python as the primary runtime language | Accepted |
| ADR-002 | Modular monolith over microservices for MVP | Accepted |
| ADR-003 | MCP as the universal tool integration standard | Accepted |
| ADR-004 | Tauri over Electron for the desktop shell | Accepted |
| ADR-005 | Graphiti + Neo4j for knowledge graph memory | Accepted |
| ADR-006 | Event bus as the sole inter-module communication path | Accepted |
| ADR-007 | LiteLLM as the LLM provider abstraction | Accepted |
| ADR-008 | Ruff as the unified linter and formatter | Accepted |

---

*New ADRs should be created using `tooling/scripts/new-adr.sh <title>`*
