"""
Buddy Built-in Plugin — Memory Tools.

Exposes Buddy's MemoryArbiter as callable tools, so the Executor can
explicitly search, record, and retrieve from memory during plan execution.

Tools:
    memory.search      — Unified search across working, episodic, semantic memory
    memory.record_fact — Store a semantic fact (subject / predicate / object)
    memory.summary     — Return a text summary of recent working memory turns
"""

from __future__ import annotations

from buddy.logging import get_logger
from buddy.memory.arbiter import MemoryArbiter
from buddy.memory.types import SearchQuery
from buddy.plugins.registry import PluginRegistry
from buddy.plugins.types import (
    ToolCall,
    ToolDefinition,
    ToolParameter,
    ToolResult,
    ToolStatus,
)

log = get_logger(__name__)

_PLUGIN_ID = "memory"


class MemoryPlugin:
    """
    Memory tool plugin backed by a shared MemoryArbiter.

    Register::

        plugin = MemoryPlugin(memory=arbiter)
        plugin.register(registry)
    """

    def __init__(self, memory: MemoryArbiter) -> None:
        self._memory = memory

    def register(self, registry: PluginRegistry) -> None:
        memory = self._memory

        # ── memory.search ─────────────────────────────────────────────
        async def _search(call: ToolCall) -> ToolResult:
            query = call.arguments.get("query", "")
            limit = int(call.arguments.get("limit", 5))
            if not query.strip():
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.ERROR,
                    error="Query cannot be empty.",
                )
            results = memory.search(SearchQuery(query=query, limit=limit))
            output = [
                {
                    "type": r.memory_type.value
                    if hasattr(r.memory_type, "value")
                    else str(r.memory_type),
                    "content": r.content,
                    "score": round(r.score, 4),
                }
                for r in results
            ]
            return ToolResult(
                call_id=call.call_id,
                tool_name=call.tool_name,
                output=output,
                metadata={"query": query, "result_count": len(output)},
            )

        registry.register(
            ToolDefinition(
                name="memory.search",
                description="Search across all Buddy memory types (working, episodic, semantic) and return ranked results.",
                plugin=_PLUGIN_ID,
                parameters=[
                    ToolParameter("query", "string", "Natural language search query."),
                    ToolParameter(
                        "limit",
                        "integer",
                        "Max results to return (default 5).",
                        required=False,
                        default=5,
                    ),
                ],
                risk_level="low",
            ),
            _search,
        )

        # ── memory.record_fact ────────────────────────────────────────
        async def _record_fact(call: ToolCall) -> ToolResult:
            subject = call.arguments.get("subject", "")
            predicate = call.arguments.get("predicate", "")
            obj = call.arguments.get("object", "")
            category = call.arguments.get("category", "general")

            if not (subject and predicate and obj):
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.ERROR,
                    error="subject, predicate, and object are all required.",
                )

            fact = memory.remember_fact(subject, predicate, obj, category=category)
            return ToolResult(
                call_id=call.call_id,
                tool_name=call.tool_name,
                output=f"Fact recorded: '{subject} {predicate} {obj}'",
                metadata={"fact_id": fact.id, "category": category},
            )

        registry.register(
            ToolDefinition(
                name="memory.record_fact",
                description="Record a semantic fact in Buddy's long-term memory (subject, predicate, object triple).",
                plugin=_PLUGIN_ID,
                parameters=[
                    ToolParameter("subject", "string", "Fact subject (e.g. 'Alice')."),
                    ToolParameter("predicate", "string", "Relationship (e.g. 'prefers')."),
                    ToolParameter("object", "string", "Fact object (e.g. 'Python')."),
                    ToolParameter(
                        "category",
                        "string",
                        "Category tag (default: general).",
                        required=False,
                        default="general",
                    ),
                ],
                risk_level="low",
            ),
            _record_fact,
        )

        # ── memory.summary ────────────────────────────────────────────
        async def _summary(call: ToolCall) -> ToolResult:
            session_id = call.arguments.get("session_id", "default_session")
            max_turns = int(call.arguments.get("max_turns", 10))
            wm = memory.get_working_memory(session_id)
            recent = wm.turns[-max_turns:] if wm.turns else []
            if not recent:
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    output="No conversation history found.",
                )
            lines = [f"{t.role}: {t.content[:200]}" for t in recent]
            summary = "\n".join(lines)
            return ToolResult(
                call_id=call.call_id,
                tool_name=call.tool_name,
                output=summary,
                metadata={"session_id": session_id, "turns_included": len(recent)},
            )

        registry.register(
            ToolDefinition(
                name="memory.summary",
                description="Return a text summary of recent conversation turns from working memory.",
                plugin=_PLUGIN_ID,
                parameters=[
                    ToolParameter(
                        "session_id",
                        "string",
                        "Session ID (default: default_session).",
                        required=False,
                        default="default_session",
                    ),
                    ToolParameter(
                        "max_turns",
                        "integer",
                        "Max turns to include (default: 10).",
                        required=False,
                        default=10,
                    ),
                ],
                risk_level="low",
            ),
            _summary,
        )

        log.info("plugin.loaded", plugin=_PLUGIN_ID, tools=3)
