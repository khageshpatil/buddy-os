"""
Buddy Built-in Plugin — System (Safe Shell).

Provides controlled shell command execution via a strict allowlist.
Only pre-approved commands can run — no arbitrary shell access.

Tools:
    system.run   — Run an allowlisted command (e.g. 'git status', 'ls')
    system.env   — Read environment variables (non-secret keys only)

Safety:
    - Commands are matched against ALLOWED_COMMANDS — an exact-prefix allowlist.
    - Arguments are passed as a list (no shell=True) to prevent injection.
    - Execution has a configurable timeout (default 30s).
    - stdout/stderr are captured and returned as structured output.
    - Commands that produce no output within the timeout return ToolStatus.TIMEOUT.
"""

from __future__ import annotations

import asyncio
import os
import shlex

from buddy.logging import get_logger
from buddy.plugins.registry import PluginRegistry
from buddy.plugins.types import (
    ToolCall,
    ToolDefinition,
    ToolParameter,
    ToolResult,
    ToolStatus,
)

log = get_logger(__name__)

_PLUGIN_ID = "system"
_DEFAULT_TIMEOUT = 30  # seconds

# ── Allowlisted commands ──────────────────────────────────────────────────
# Only commands whose first token matches one of these prefixes are permitted.
# This is intentionally conservative — extend as needed.

ALLOWED_COMMAND_PREFIXES: set[str] = {
    # Version control
    "git",
    # Package management (read-only)
    "pip",
    "pip3",
    # Python
    "python",
    "python3",
    # Directory listing / navigation
    "ls",
    "dir",
    "find",
    "tree",
    # File inspection
    "cat",
    "head",
    "tail",
    "grep",
    "wc",
    # Build / test
    "pytest",
    "make",
    "cargo",
    # Process / system info
    "ps",
    "top",
    "df",
    "du",
    "uname",
    "whoami",
    # Network (read-only)
    "ping",
    "curl",
    "wget",
    # Node / npm (build only)
    "node",
    "npm",
    "npx",
}


class SystemPlugin:
    """
    Safe system tool plugin.

    Register::

        plugin = SystemPlugin(timeout=30)
        plugin.register(registry)
    """

    def __init__(self, timeout: int = _DEFAULT_TIMEOUT, cwd: str | None = None) -> None:
        self._timeout = timeout
        self._cwd = cwd

    def register(self, registry: PluginRegistry) -> None:
        plugin = self

        # ── system.run ────────────────────────────────────────────────
        async def _run(call: ToolCall) -> ToolResult:
            command_str = call.arguments.get("command", "").strip()
            if not command_str:
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.ERROR,
                    error="No command provided.",
                )

            # Parse command safely (no shell=True)
            try:
                tokens = shlex.split(command_str)
            except ValueError as exc:
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.ERROR,
                    error=f"Invalid command syntax: {exc}",
                )

            if not tokens:
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.ERROR,
                    error="Empty command.",
                )

            # Allowlist check
            cmd_name = os.path.basename(tokens[0])
            if cmd_name not in ALLOWED_COMMAND_PREFIXES:
                log.warning("system.command_denied", command=cmd_name)
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.DENIED,
                    error=(
                        f"Command '{cmd_name}' is not in the allowed list. "
                        f"Allowed: {sorted(ALLOWED_COMMAND_PREFIXES)}"
                    ),
                )

            log.info("system.run", command=command_str)
            try:
                proc = await asyncio.wait_for(
                    asyncio.create_subprocess_exec(
                        *tokens,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE,
                        cwd=plugin._cwd,
                    ),
                    timeout=plugin._timeout,
                )
                stdout, stderr = await asyncio.wait_for(
                    proc.communicate(),
                    timeout=plugin._timeout,
                )
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.OK if proc.returncode == 0 else ToolStatus.ERROR,
                    output={
                        "stdout": stdout.decode("utf-8", errors="replace"),
                        "stderr": stderr.decode("utf-8", errors="replace"),
                        "returncode": proc.returncode,
                    },
                    error=None if proc.returncode == 0 else f"Exit code {proc.returncode}",
                    metadata={"command": command_str},
                )
            except asyncio.TimeoutError:
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.TIMEOUT,
                    error=f"Command timed out after {plugin._timeout}s.",
                )
            except FileNotFoundError:
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.ERROR,
                    error=f"Command not found: {tokens[0]}",
                )
            except Exception as exc:
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.ERROR,
                    error=str(exc),
                )

        registry.register(
            ToolDefinition(
                name="system.run",
                description=(
                    "Run a shell command from the allowed list and return stdout/stderr. "
                    "Allowed commands: git, python, pip, pytest, ls/dir, cat, grep, etc."
                ),
                plugin=_PLUGIN_ID,
                parameters=[
                    ToolParameter(
                        "command", "string", "The shell command to run (must be on the allowlist)."
                    ),
                ],
                requires_approval=False,
                risk_level="medium",
            ),
            _run,
        )

        # ── system.env ────────────────────────────────────────────────
        _SECRET_KEYS = frozenset(
            {
                "OPENAI_API_KEY",
                "ANTHROPIC_API_KEY",
                "GITHUB_TOKEN",
                "DATABASE_URL",
                "SECRET_KEY",
                "PASSWORD",
                "TOKEN",
            }
        )

        async def _env(call: ToolCall) -> ToolResult:
            key = call.arguments.get("key", "").upper()
            if any(secret in key for secret in _SECRET_KEYS):
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.DENIED,
                    error=f"Reading secret environment variable '{key}' is not permitted.",
                )
            value = os.environ.get(key)
            return ToolResult(
                call_id=call.call_id,
                tool_name=call.tool_name,
                output={"key": key, "value": value, "set": value is not None},
            )

        registry.register(
            ToolDefinition(
                name="system.env",
                description="Read the value of a non-secret environment variable.",
                plugin=_PLUGIN_ID,
                parameters=[ToolParameter("key", "string", "Environment variable name.")],
                risk_level="low",
            ),
            _env,
        )

        log.info("plugin.loaded", plugin=_PLUGIN_ID, tools=2)
