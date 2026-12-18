"""
Buddy Plugins — Plugin Host.

The PluginHost is the top-level facade that:
  1. Creates a PluginRegistry
  2. Loads and registers all built-in plugins
  3. Exposes a single dispatch() entry point used by the Executor

The Executor only knows about the PluginHost interface — it never directly
imports plugin implementations. This keeps the cognitive layer decoupled
from tool runtimes.

Usage (from Executor or tests)::

    host = PluginHost.create_default(memory=memory_arbiter)
    result = await host.dispatch(ToolCall(tool_name="filesystem.read", arguments={"path": "README.md"}))

Or with dependency injection::

    host = PluginHost(registry=my_registry)  # custom plugins only
"""

from __future__ import annotations

from pathlib import Path

from buddy.logging import get_logger
from buddy.memory.arbiter import MemoryArbiter
from buddy.plugins.builtins.filesystem import FilesystemPlugin
from buddy.plugins.builtins.memory_tools import MemoryPlugin
from buddy.plugins.builtins.system import SystemPlugin
from buddy.plugins.registry import PluginRegistry
from buddy.plugins.types import ToolCall, ToolDefinition, ToolResult

log = get_logger(__name__)


class PluginHost:
    """
    Facade for the plugin runtime.

    Provides:
    - dispatch(ToolCall) → ToolResult
    - list_tools() → list of all registered ToolDefinitions
    - tool_schemas() → OpenAI-compatible function schema list
    - __contains__ for "filesystem.read" in host checks
    """

    def __init__(self, registry: PluginRegistry) -> None:
        self._registry = registry

    # ── Factory ───────────────────────────────────────────────────────

    @classmethod
    def create_default(
        cls,
        *,
        memory: MemoryArbiter | None = None,
        data_dir: Path | None = None,
        system_cwd: str | None = None,
    ) -> PluginHost:
        """
        Create a PluginHost with all built-in plugins registered.

        Args:
            memory:     MemoryArbiter instance to share with the MemoryPlugin.
                        If None, an empty in-memory arbiter is created.
            data_dir:   Filesystem sandbox root. If None, sandbox is disabled
                        (all paths allowed — suitable for dev mode).
            system_cwd: Working directory for system.run commands.

        Returns:
            Fully configured PluginHost.
        """
        registry = PluginRegistry()

        # Filesystem tools
        FilesystemPlugin(data_dir=data_dir).register(registry)

        # System tools
        SystemPlugin(cwd=system_cwd).register(registry)

        # Memory tools (requires a MemoryArbiter)
        arb = memory or MemoryArbiter()
        MemoryPlugin(memory=arb).register(registry)

        log.info(
            "plugin_host.created",
            total_tools=len(registry),
            tools=registry.tool_names,
        )
        return cls(registry=registry)

    # ── Dispatch ──────────────────────────────────────────────────────

    async def dispatch(self, call: ToolCall) -> ToolResult:
        """Dispatch a ToolCall to its registered handler."""
        return await self._registry.dispatch(call)

    # ── Introspection ─────────────────────────────────────────────────

    def list_tools(self, plugin: str | None = None) -> list[ToolDefinition]:
        return self._registry.list_tools(plugin=plugin)

    def tool_schemas(self) -> list[dict]:
        """OpenAI-compatible function schemas for all registered tools."""
        return self._registry.to_schemas()

    def get_definition(self, tool_name: str) -> ToolDefinition | None:
        return self._registry.get_definition(tool_name)

    @property
    def tool_names(self) -> list[str]:
        return self._registry.tool_names

    def __contains__(self, tool_name: str) -> bool:
        return tool_name in self._registry

    def __len__(self) -> int:
        return len(self._registry)
