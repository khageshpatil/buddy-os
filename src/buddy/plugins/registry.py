"""
Buddy Plugins — Plugin Registry.

The PluginRegistry is the single source of truth for all available tools.
It maps tool names to handler coroutines (callables) and stores their
ToolDefinition schemas.

Architecture:
    PluginHost → PluginRegistry → handler_fn(ToolCall) → ToolResult
    Executor → PluginHost.dispatch(ToolCall) → ToolResult

Usage::

    registry = PluginRegistry()

    @registry.register_tool(
        name="filesystem.read",
        description="Read a file from the local filesystem",
        plugin="filesystem",
        parameters=[ToolParameter("path", "string", "Absolute path to file")],
    )
    async def read_file(call: ToolCall) -> ToolResult:
        ...

    # Or register a pre-built plugin's tools:
    from buddy.plugins.builtins.filesystem import FilesystemPlugin
    FilesystemPlugin().register(registry)
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from buddy.logging import get_logger
from buddy.plugins.types import ToolCall, ToolDefinition, ToolParameter, ToolResult, ToolStatus

log = get_logger(__name__)

# Type alias for a tool handler coroutine
ToolHandler = Callable[[ToolCall], Awaitable[ToolResult]]


class PluginRegistry:
    """
    Central registry mapping tool names to async handler functions.

    Thread-safety: Registration is expected at startup time (single-threaded).
    Dispatch is read-only and safe for concurrent async calls.
    """

    def __init__(self) -> None:
        self._definitions: dict[str, ToolDefinition] = {}
        self._handlers: dict[str, ToolHandler] = {}

    # ── Registration ──────────────────────────────────────────────────

    def register(
        self,
        definition: ToolDefinition,
        handler: ToolHandler,
    ) -> None:
        """
        Register a tool definition and its async handler.

        Args:
            definition: ToolDefinition describing the tool's schema.
            handler:    Async callable: (ToolCall) → ToolResult.

        Raises:
            ValueError: If a tool with the same name is already registered.
        """
        if definition.name in self._definitions:
            raise ValueError(f"Tool '{definition.name}' is already registered.")
        self._definitions[definition.name] = definition
        self._handlers[definition.name] = handler
        log.debug("plugin.registered", tool=definition.name, plugin=definition.plugin)

    def register_tool(
        self,
        *,
        name: str,
        description: str,
        plugin: str,
        parameters: list[ToolParameter] | None = None,
        requires_approval: bool = False,
        risk_level: str = "low",
    ):
        """Decorator-style registration. Returns the original handler unchanged."""

        def decorator(handler: ToolHandler) -> ToolHandler:
            defn = ToolDefinition(
                name=name,
                description=description,
                plugin=plugin,
                parameters=parameters or [],
                requires_approval=requires_approval,
                risk_level=risk_level,
            )
            self.register(defn, handler)
            return handler

        return decorator

    # ── Lookup ────────────────────────────────────────────────────────

    def get_definition(self, tool_name: str) -> ToolDefinition | None:
        return self._definitions.get(tool_name)

    def get_handler(self, tool_name: str) -> ToolHandler | None:
        return self._handlers.get(tool_name)

    def list_tools(self, plugin: str | None = None) -> list[ToolDefinition]:
        """Return all registered tool definitions, optionally filtered by plugin."""
        tools = list(self._definitions.values())
        if plugin:
            tools = [t for t in tools if t.plugin == plugin]
        return tools

    def to_schemas(self) -> list[dict]:
        """Export all tool definitions as OpenAI-compatible function schema dicts."""
        return [defn.to_schema() for defn in self._definitions.values()]

    @property
    def tool_names(self) -> list[str]:
        return list(self._definitions.keys())

    def __len__(self) -> int:
        return len(self._definitions)

    def __contains__(self, tool_name: str) -> bool:
        return tool_name in self._definitions

    # ── Dispatch ──────────────────────────────────────────────────────

    async def dispatch(self, call: ToolCall) -> ToolResult:
        """
        Dispatch a ToolCall to its registered handler.

        If the tool is not found, returns a ToolResult with status=DENIED.
        Exceptions from handlers are caught and returned as ERROR results.
        """
        handler = self._handlers.get(call.tool_name)
        if handler is None:
            log.warning("plugin.tool_not_found", tool=call.tool_name)
            return ToolResult(
                call_id=call.call_id,
                tool_name=call.tool_name,
                status=ToolStatus.DENIED,
                error=f"Tool '{call.tool_name}' is not registered.",
            )

        try:
            result = await handler(call)
            log.debug(
                "plugin.dispatch_ok",
                tool=call.tool_name,
                status=result.status.value,
            )
            return result
        except Exception as exc:
            log.error("plugin.dispatch_error", tool=call.tool_name, error=str(exc))
            return ToolResult(
                call_id=call.call_id,
                tool_name=call.tool_name,
                status=ToolStatus.ERROR,
                error=str(exc),
            )
