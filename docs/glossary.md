# Glossary

Key terms used throughout the Buddy OS codebase and documentation.

| Term | Definition |
|---|---|
| **Kernel** | The runtime engine of Buddy. Responsible for scheduling, state, events, and module lifecycle. Makes NO cognitive decisions. |
| **Cognitive Engine** | The reasoning layer. Implements the dual-process model (System 1 / System 2) and all decision-making. |
| **Event Bus** | The central message-passing backbone. All inter-module communication flows exclusively through the Event Bus. |
| **KernelModule** | The base interface that every Buddy subsystem must implement. Defines lifecycle methods: `start`, `stop`, `health_check`, `checkpoint`. |
| **System 1** | The fast cognitive path. Pattern-matching and cached responses. Target latency < 200ms. No LLM call required. |
| **System 2** | The deliberate cognitive path. Full LLM reasoning, planning, and tool use. |
| **Cognitive Router** | The module that classifies incoming tasks and routes them to System 1 or System 2. |
| **Planner** | The System 2 module that decomposes complex goals into multi-step executable plans. |
| **MCP** | Model Context Protocol. An open standard for connecting LLMs to external tools and data sources. |
| **MCP Server** | An external process that exposes tools to Buddy via the MCP protocol. |
| **WAL** | Write-Ahead Log. A crash-recovery mechanism where state changes are logged before being applied. |
| **Context Window** | The token budget allocated to a single LLM inference call, assembled by the Attention Model from relevant memories. |
| **Episodic Memory** | Time-stamped records of past conversations and events. Stored in PostgreSQL/pgvector. |
| **Semantic Memory** | Factual knowledge extracted from interactions. Stored in PostgreSQL/pgvector. |
| **Working Memory** | The active conversation context. Volatile, token-limited, stored in Redis. |
| **Knowledge Graph** | Entity relationship graph with temporal edges. Stored in Neo4j via Graphiti. |
| **Trust Model** | A per-domain system that grants Buddy increasing autonomy as it demonstrates reliable behavior. |
| **Proactive Engine** | The background scanner that monitors goals, calendar, and environment to offer unsolicited but useful assistance. |
| **ADR** | Architectural Decision Record. Documents a significant design decision with context and trade-offs. |
| **RFC** | Request for Comments. A proposal for a significant change, discussed publicly before implementation. |
