"""
Buddy Plugins — Tool type definitions.

Every tool in the Buddy plugin system follows these schemas:
- ToolDefinition: Declares what a tool does (name, description, parameters schema)
- ToolCall: A concrete invocation (tool name + arguments)
- ToolResult: The outcome of running a tool call

This module is intentionally dependency-free — it only uses stdlib and pydantic
so it can be imported anywhere without pulling in plugin runtimes.

Design:
    Tools follow the JSON Schema pattern used by OpenAI function-calling and MCP.
    The executor constructs ToolCall objects, passes them to the PluginHost,
    and receives a ToolResult back — all without knowing which plugin handles it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ToolStatus(str, Enum):
    """Outcome of a tool invocation."""

    OK = "ok"
    ERROR = "error"
    TIMEOUT = "timeout"
    DENIED = "denied"  # Blocked by risk gate / sandbox policy


@dataclass
class ToolParameter:
    """Single parameter in a tool's JSON Schema definition."""

    name: str
    type: str  # "string", "integer", "boolean", "object", "array"
    description: str = ""
    required: bool = True
    enum: list[str] | None = None  # Allowed values
    default: Any = None


@dataclass
class ToolDefinition:
    """
    Describes a tool that can be called by the Executor.

    Compatible with OpenAI function-calling and MCP tool schemas.
    The JSON Schema representation is generated lazily via to_schema().

    Attributes:
        name:        Unique dot-namespaced identifier (e.g. "filesystem.read")
        description: One-line description surfaced to the LLM for tool selection.
        plugin:      Owning plugin identifier (e.g. "filesystem", "github")
        parameters:  List of ToolParameter definitions.
        requires_approval: If True, executor must pause and ask user before invoking.
        risk_level:  "low" | "medium" | "high" — used for approval gate decisions.
    """

    name: str
    description: str
    plugin: str
    parameters: list[ToolParameter] = field(default_factory=list)
    requires_approval: bool = False
    risk_level: str = "low"

    def to_schema(self) -> dict[str, Any]:
        """Export as an OpenAI-compatible function schema dict."""
        properties: dict[str, Any] = {}
        required_params: list[str] = []

        for param in self.parameters:
            prop: dict[str, Any] = {
                "type": param.type,
                "description": param.description,
            }
            if param.enum:
                prop["enum"] = param.enum
            if param.default is not None:
                prop["default"] = param.default
            properties[param.name] = prop
            if param.required:
                required_params.append(param.name)

        return {
            "name": self.name,
            "description": self.description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required_params,
            },
        }


@dataclass
class ToolCall:
    """
    A concrete request to invoke a tool.

    Created by the Executor when it processes a plan step with a non-None tool field.
    """

    tool_name: str  # Must match a ToolDefinition.name
    arguments: dict[str, Any] = field(default_factory=dict)
    call_id: str = ""  # Trace correlation ID


@dataclass
class ToolResult:
    """
    The result of executing a ToolCall.

    Always returned — errors are expressed via status + error fields,
    never via exceptions (unless the plugin itself is broken).
    """

    call_id: str
    tool_name: str
    status: ToolStatus = ToolStatus.OK
    output: Any = None  # Tool-specific output (string, dict, list, …)
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_ok(self) -> bool:
        return self.status == ToolStatus.OK

    def as_text(self) -> str:
        """Return a human-readable summary for injection into prompts."""
        if self.status == ToolStatus.OK:
            if isinstance(self.output, str):
                return self.output
            return str(self.output)
        return f"[Tool Error: {self.error}]"
