"""
Buddy Plugins — MCP plugin runtime and tool dispatch layer.

Quick start::

    from buddy.plugins import PluginHost
    from buddy.memory.arbiter import MemoryArbiter

    host = PluginHost.create_default(memory=MemoryArbiter())
    result = await host.dispatch(ToolCall(tool_name="filesystem.read", arguments={"path": "README.md"}))

Available built-in tools (10 total):
    filesystem.read     — Read a file (text/binary)
    filesystem.write    — Write text to a file [approval required]
    filesystem.list     — List directory contents
    filesystem.exists   — Check if a path exists
    filesystem.delete   — Delete a file/dir [approval required]
    system.run          — Run an allowlisted shell command
    system.env          — Read a non-secret env variable
    memory.search       — Search across all memory types
    memory.record_fact  — Persist a semantic fact
    memory.summary      — Summarise recent conversation turns

References:
    - docs/architecture/design-document.md (Section: Plugin Runtime)
    - https://modelcontextprotocol.io/
"""

from buddy.plugins.host import PluginHost
from buddy.plugins.registry import PluginRegistry
from buddy.plugins.types import ToolCall, ToolDefinition, ToolResult, ToolStatus

__all__ = [
    "PluginHost",
    "PluginRegistry",
    "ToolCall",
    "ToolDefinition",
    "ToolResult",
    "ToolStatus",
]
