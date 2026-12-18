"""
Buddy Built-in Plugin — Filesystem.

Provides safe, sandboxed read/write access to the local filesystem.

Tools:
    filesystem.read      — Read a file's contents (text or binary)
    filesystem.write     — Write content to a file (creates parent dirs)
    filesystem.list      — List files in a directory
    filesystem.exists    — Check whether a path exists
    filesystem.delete    — Delete a file (requires_approval=True)

Safety:
    - All paths are resolved to absolute paths.
    - Access is restricted to the configured data_dir unless BUDDY_UNSAFE_FS=1.
    - Binary files return base64-encoded content with a size cap (1 MB default).
    - Destructive operations (delete, write) are gated on requires_approval.
"""

from __future__ import annotations

import base64
from pathlib import Path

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

_PLUGIN_ID = "filesystem"
_MAX_READ_BYTES = 1 * 1024 * 1024  # 1 MB

_ALLOWED_TEXT_EXTENSIONS = {
    ".py",
    ".txt",
    ".md",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".cfg",
    ".ini",
    ".env",
    ".sh",
    ".bash",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".html",
    ".css",
    ".rs",
    ".go",
    ".java",
    ".c",
    ".cpp",
    ".h",
    ".csv",
    ".log",
    ".xml",
}


class FilesystemPlugin:
    """
    Bundled filesystem tool plugin.

    Register all filesystem tools into a PluginRegistry with::

        plugin = FilesystemPlugin(data_dir=Path("/my/workspace"))
        plugin.register(registry)
    """

    def __init__(self, data_dir: Path | None = None) -> None:
        # Allow any path when data_dir is None (dev mode)
        self._data_dir: Path | None = data_dir.resolve() if data_dir else None

    def _resolve_path(self, path_str: str) -> Path:
        """
        Resolve path string to an absolute Path, enforcing sandbox.

        Raises:
            PermissionError: If the path escapes the configured data_dir sandbox.
        """
        p = Path(path_str).resolve()
        if self._data_dir is not None:
            try:
                p.relative_to(self._data_dir)
            except ValueError as exc:
                raise PermissionError(
                    f"Path '{p}' is outside the allowed sandbox '{self._data_dir}'. "
                    "Set BUDDY_DATA_DIR or use an unrestricted data_dir=None for dev mode."
                ) from exc
        return p

    def register(self, registry: PluginRegistry) -> None:
        """Register all filesystem tools into the given PluginRegistry."""
        plugin = self

        # ── filesystem.read ───────────────────────────────────────────
        async def _read(call: ToolCall) -> ToolResult:
            path_str = call.arguments.get("path", "")
            encoding = call.arguments.get("encoding", "utf-8")
            try:
                p = plugin._resolve_path(path_str)
                if not p.exists():
                    return ToolResult(
                        call_id=call.call_id,
                        tool_name=call.tool_name,
                        status=ToolStatus.ERROR,
                        error=f"File not found: {p}",
                    )
                size = p.stat().st_size
                if size > _MAX_READ_BYTES:
                    return ToolResult(
                        call_id=call.call_id,
                        tool_name=call.tool_name,
                        status=ToolStatus.ERROR,
                        error=f"File too large ({size} bytes). Max: {_MAX_READ_BYTES}.",
                    )
                suffix = p.suffix.lower()
                if suffix in _ALLOWED_TEXT_EXTENSIONS or p.stat().st_size == 0:
                    content = p.read_text(encoding=encoding, errors="replace")
                    return ToolResult(
                        call_id=call.call_id,
                        tool_name=call.tool_name,
                        output=content,
                        metadata={"path": str(p), "size_bytes": size, "encoding": encoding},
                    )
                else:
                    raw = p.read_bytes()
                    b64 = base64.b64encode(raw).decode("ascii")
                    return ToolResult(
                        call_id=call.call_id,
                        tool_name=call.tool_name,
                        output=b64,
                        metadata={"path": str(p), "size_bytes": size, "encoding": "base64"},
                    )
            except PermissionError as exc:
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.DENIED,
                    error=str(exc),
                )
            except Exception as exc:
                log.error("filesystem.read_error", path=path_str, error=str(exc))
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.ERROR,
                    error=str(exc),
                )

        registry.register(
            ToolDefinition(
                name="filesystem.read",
                description="Read the contents of a local file. Returns text for code/text files, base64 for binary.",
                plugin=_PLUGIN_ID,
                parameters=[
                    ToolParameter(
                        "path", "string", "Absolute or relative path to the file to read."
                    ),
                    ToolParameter(
                        "encoding",
                        "string",
                        "Text encoding (default: utf-8).",
                        required=False,
                        default="utf-8",
                    ),
                ],
                risk_level="low",
            ),
            _read,
        )

        # ── filesystem.write ──────────────────────────────────────────
        async def _write(call: ToolCall) -> ToolResult:
            path_str = call.arguments.get("path", "")
            content = call.arguments.get("content", "")
            encoding = call.arguments.get("encoding", "utf-8")
            try:
                p = plugin._resolve_path(path_str)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content, encoding=encoding)
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    output=f"Written {len(content)} characters to {p}",
                    metadata={"path": str(p), "size_bytes": p.stat().st_size},
                )
            except PermissionError as exc:
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.DENIED,
                    error=str(exc),
                )
            except Exception as exc:
                log.error("filesystem.write_error", path=path_str, error=str(exc))
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.ERROR,
                    error=str(exc),
                )

        registry.register(
            ToolDefinition(
                name="filesystem.write",
                description="Write text content to a local file. Creates parent directories if needed.",
                plugin=_PLUGIN_ID,
                parameters=[
                    ToolParameter("path", "string", "Destination file path."),
                    ToolParameter("content", "string", "Text content to write."),
                    ToolParameter(
                        "encoding",
                        "string",
                        "Encoding (default: utf-8).",
                        required=False,
                        default="utf-8",
                    ),
                ],
                requires_approval=True,
                risk_level="medium",
            ),
            _write,
        )

        # ── filesystem.list ───────────────────────────────────────────
        async def _list(call: ToolCall) -> ToolResult:
            path_str = call.arguments.get("path", ".")
            pattern = call.arguments.get("pattern", "*")
            try:
                p = plugin._resolve_path(path_str)
                if not p.is_dir():
                    return ToolResult(
                        call_id=call.call_id,
                        tool_name=call.tool_name,
                        status=ToolStatus.ERROR,
                        error=f"Not a directory: {p}",
                    )
                entries = [
                    {
                        "name": entry.name,
                        "path": str(entry),
                        "type": "dir" if entry.is_dir() else "file",
                        "size_bytes": entry.stat().st_size if entry.is_file() else None,
                    }
                    for entry in sorted(p.glob(pattern))
                ]
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    output=entries,
                    metadata={"path": str(p), "count": len(entries)},
                )
            except PermissionError as exc:
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.DENIED,
                    error=str(exc),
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
                name="filesystem.list",
                description="List files and directories at a given path.",
                plugin=_PLUGIN_ID,
                parameters=[
                    ToolParameter("path", "string", "Directory path to list."),
                    ToolParameter(
                        "pattern",
                        "string",
                        "Glob pattern (default: *).",
                        required=False,
                        default="*",
                    ),
                ],
                risk_level="low",
            ),
            _list,
        )

        # ── filesystem.exists ─────────────────────────────────────────
        async def _exists(call: ToolCall) -> ToolResult:
            path_str = call.arguments.get("path", "")
            try:
                p = plugin._resolve_path(path_str)
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    output={"exists": p.exists(), "is_file": p.is_file(), "is_dir": p.is_dir()},
                )
            except PermissionError as exc:
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.DENIED,
                    error=str(exc),
                )

        registry.register(
            ToolDefinition(
                name="filesystem.exists",
                description="Check whether a path exists on the local filesystem.",
                plugin=_PLUGIN_ID,
                parameters=[ToolParameter("path", "string", "Path to check.")],
                risk_level="low",
            ),
            _exists,
        )

        # ── filesystem.delete ─────────────────────────────────────────
        async def _delete(call: ToolCall) -> ToolResult:
            path_str = call.arguments.get("path", "")
            try:
                p = plugin._resolve_path(path_str)
                if not p.exists():
                    return ToolResult(
                        call_id=call.call_id,
                        tool_name=call.tool_name,
                        status=ToolStatus.ERROR,
                        error=f"Path not found: {p}",
                    )
                if p.is_dir():
                    import shutil

                    shutil.rmtree(p)
                    return ToolResult(
                        call_id=call.call_id,
                        tool_name=call.tool_name,
                        output=f"Directory deleted: {p}",
                    )
                p.unlink()
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    output=f"File deleted: {p}",
                )
            except PermissionError as exc:
                return ToolResult(
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    status=ToolStatus.DENIED,
                    error=str(exc),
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
                name="filesystem.delete",
                description="Delete a file or directory from the local filesystem. Irreversible.",
                plugin=_PLUGIN_ID,
                parameters=[ToolParameter("path", "string", "Path to delete.")],
                requires_approval=True,
                risk_level="high",
            ),
            _delete,
        )

        log.info("plugin.loaded", plugin=_PLUGIN_ID, tools=5)
