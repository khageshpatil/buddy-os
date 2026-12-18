"""
Unit tests for the Buddy Plugin System (Milestone 7).

Coverage:
- PluginRegistry: registration, lookup, dispatch, error containment
- ToolDefinition: JSON Schema export
- FilesystemPlugin: read, write, list, exists, delete, sandbox enforcement
- SystemPlugin: allowlist enforcement, env var secret blocking
- MemoryPlugin: search, record_fact, summary
- PluginHost: create_default, dispatch, introspection
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

from buddy.memory.arbiter import MemoryArbiter
from buddy.plugins import (
    PluginHost,
    PluginRegistry,
    ToolCall,
    ToolDefinition,
    ToolResult,
    ToolStatus,
)
from buddy.plugins.builtins.filesystem import FilesystemPlugin
from buddy.plugins.builtins.memory_tools import MemoryPlugin
from buddy.plugins.builtins.system import SystemPlugin
from buddy.plugins.types import ToolParameter

# ── ToolDefinition Schema ─────────────────────────────────────────────────


class TestToolDefinitionSchema:
    def test_to_schema_basic(self):
        defn = ToolDefinition(
            name="test.foo",
            description="Test tool",
            plugin="test",
            parameters=[
                ToolParameter("path", "string", "File path"),
                ToolParameter("limit", "integer", "Max count", required=False, default=10),
            ],
        )
        schema = defn.to_schema()
        assert schema["name"] == "test.foo"
        assert schema["description"] == "Test tool"
        assert "path" in schema["parameters"]["properties"]
        assert "limit" in schema["parameters"]["properties"]
        assert "path" in schema["parameters"]["required"]
        assert "limit" not in schema["parameters"]["required"]

    def test_to_schema_enum(self):
        defn = ToolDefinition(
            name="test.bar",
            description="Bar",
            plugin="test",
            parameters=[
                ToolParameter("mode", "string", "Mode", enum=["read", "write"]),
            ],
        )
        schema = defn.to_schema()
        assert schema["parameters"]["properties"]["mode"]["enum"] == ["read", "write"]

    def test_no_params(self):
        defn = ToolDefinition(name="test.noop", description="Noop", plugin="test")
        schema = defn.to_schema()
        assert schema["parameters"]["properties"] == {}
        assert schema["parameters"]["required"] == []


# ── PluginRegistry ────────────────────────────────────────────────────────


class TestPluginRegistry:
    def setup_method(self):
        self.registry = PluginRegistry()

    def _make_handler(self, output="ok"):
        async def handler(call: ToolCall) -> ToolResult:
            return ToolResult(call_id=call.call_id, tool_name=call.tool_name, output=output)

        return handler

    def test_register_and_lookup(self):
        defn = ToolDefinition(name="x.y", description="XY", plugin="x")
        self.registry.register(defn, self._make_handler())
        assert "x.y" in self.registry
        assert self.registry.get_definition("x.y") is defn

    def test_duplicate_raises(self):
        defn = ToolDefinition(name="x.z", description="XZ", plugin="x")
        self.registry.register(defn, self._make_handler())
        with pytest.raises(ValueError, match="already registered"):
            self.registry.register(defn, self._make_handler())

    def test_list_tools_no_filter(self):
        self.registry.register(ToolDefinition("a.1", "A1", "a"), self._make_handler())
        self.registry.register(ToolDefinition("b.1", "B1", "b"), self._make_handler())
        assert len(self.registry.list_tools()) == 2

    def test_list_tools_plugin_filter(self):
        self.registry.register(ToolDefinition("a.1", "A1", "a"), self._make_handler())
        self.registry.register(ToolDefinition("b.1", "B1", "b"), self._make_handler())
        assert len(self.registry.list_tools(plugin="a")) == 1

    async def test_dispatch_ok(self):
        defn = ToolDefinition(name="t.ok", description="Ok", plugin="t")
        self.registry.register(defn, self._make_handler("hello"))
        result = await self.registry.dispatch(ToolCall(tool_name="t.ok"))
        assert result.is_ok
        assert result.output == "hello"

    async def test_dispatch_unknown_tool(self):
        result = await self.registry.dispatch(ToolCall(tool_name="no.such.tool"))
        assert result.status == ToolStatus.DENIED
        assert "not registered" in result.error

    async def test_dispatch_handler_exception_caught(self):
        async def bad_handler(call: ToolCall) -> ToolResult:
            raise RuntimeError("Boom!")

        self.registry.register(ToolDefinition("t.bad", "Bad", "t"), bad_handler)
        result = await self.registry.dispatch(ToolCall(tool_name="t.bad"))
        assert result.status == ToolStatus.ERROR
        assert "Boom" in result.error

    def test_decorator_registration(self):
        @self.registry.register_tool(name="t.dec", description="Dec", plugin="t")
        async def my_handler(call: ToolCall) -> ToolResult:
            return ToolResult(call_id="", tool_name="t.dec", output="dec")

        assert "t.dec" in self.registry

    def test_to_schemas(self):
        self.registry.register(ToolDefinition("s.1", "S1", "s"), self._make_handler())
        schemas = self.registry.to_schemas()
        assert len(schemas) == 1
        assert schemas[0]["name"] == "s.1"


# ── FilesystemPlugin ──────────────────────────────────────────────────────


class TestFilesystemPlugin:
    def setup_method(self):
        self.tmpdir = Path(tempfile.mkdtemp())
        registry = PluginRegistry()
        FilesystemPlugin(data_dir=self.tmpdir).register(registry)
        self.registry = registry

    async def _dispatch(self, tool: str, **args) -> ToolResult:
        return await self.registry.dispatch(ToolCall(tool_name=tool, arguments=args))

    async def test_write_then_read(self):
        path = str(self.tmpdir / "test.txt")
        write_result = await self._dispatch("filesystem.write", path=path, content="Hello Buddy!")
        assert write_result.is_ok

        read_result = await self._dispatch("filesystem.read", path=path)
        assert read_result.is_ok
        assert "Hello Buddy!" in read_result.output

    async def test_read_nonexistent(self):
        result = await self._dispatch("filesystem.read", path=str(self.tmpdir / "nope.txt"))
        assert result.status == ToolStatus.ERROR
        assert "not found" in result.error.lower()

    async def test_list_directory(self):
        (self.tmpdir / "a.txt").write_text("a")
        (self.tmpdir / "b.txt").write_text("b")
        result = await self._dispatch("filesystem.list", path=str(self.tmpdir))
        assert result.is_ok
        names = [e["name"] for e in result.output]
        assert "a.txt" in names
        assert "b.txt" in names

    async def test_exists_true(self):
        p = self.tmpdir / "exists.txt"
        p.write_text("yes")
        result = await self._dispatch("filesystem.exists", path=str(p))
        assert result.is_ok
        assert result.output["exists"] is True

    async def test_exists_false(self):
        result = await self._dispatch("filesystem.exists", path=str(self.tmpdir / "nope.txt"))
        assert result.is_ok
        assert result.output["exists"] is False

    async def test_delete_file(self):
        p = self.tmpdir / "to_delete.txt"
        p.write_text("bye")
        result = await self._dispatch("filesystem.delete", path=str(p))
        assert result.is_ok
        assert not p.exists()

    async def test_sandbox_escape_denied(self):
        outside_path = str(Path(tempfile.gettempdir()) / "secret.txt")
        result = await self._dispatch("filesystem.read", path=outside_path)
        assert result.status == ToolStatus.DENIED


# ── SystemPlugin ──────────────────────────────────────────────────────────


class TestSystemPlugin:
    def setup_method(self):
        registry = PluginRegistry()
        SystemPlugin().register(registry)
        self.registry = registry

    async def _dispatch(self, tool: str, **args) -> ToolResult:
        return await self.registry.dispatch(ToolCall(tool_name=tool, arguments=args))

    async def test_allowlisted_command(self):
        result = await self._dispatch("system.run", command="python --version")
        # Should not be denied even if the command itself fails on some systems
        assert result.status != ToolStatus.DENIED

    async def test_blocked_command(self):
        result = await self._dispatch("system.run", command="rm -rf /")
        assert result.status == ToolStatus.DENIED

    async def test_blocked_command_powershell(self):
        result = await self._dispatch("system.run", command="del /F /Q C:\\Windows")
        assert result.status == ToolStatus.DENIED

    async def test_env_nonexistent_key(self):
        result = await self._dispatch("system.env", key="BUDDY_NONEXISTENT_12345")
        assert result.is_ok
        assert result.output["set"] is False

    async def test_env_secret_blocked(self):
        result = await self._dispatch("system.env", key="OPENAI_API_KEY")
        assert result.status == ToolStatus.DENIED

    async def test_env_public_key(self):
        os.environ["BUDDY_TEST_PUBLIC"] = "hello"
        result = await self._dispatch("system.env", key="BUDDY_TEST_PUBLIC")
        assert result.is_ok
        assert result.output["value"] == "hello"
        del os.environ["BUDDY_TEST_PUBLIC"]


# ── MemoryPlugin ──────────────────────────────────────────────────────────


class TestMemoryPlugin:
    def setup_method(self):
        self.memory = MemoryArbiter()
        registry = PluginRegistry()
        MemoryPlugin(memory=self.memory).register(registry)
        self.registry = registry

    async def _dispatch(self, tool: str, **args) -> ToolResult:
        return await self.registry.dispatch(ToolCall(tool_name=tool, arguments=args))

    async def test_search_empty(self):
        result = await self._dispatch("memory.search", query="python")
        assert result.is_ok
        assert isinstance(result.output, list)

    async def test_record_fact_then_search(self):
        await self._dispatch(
            "memory.record_fact",
            subject="Alice",
            predicate="prefers",
            object="Python",
        )
        result = await self._dispatch("memory.search", query="Alice Python")
        assert result.is_ok

    async def test_record_fact_missing_fields(self):
        result = await self._dispatch("memory.record_fact", subject="X")
        assert result.status == ToolStatus.ERROR

    async def test_summary_empty(self):
        result = await self._dispatch("memory.summary", session_id="test_sess_empty")
        assert result.is_ok
        assert "No conversation" in result.output

    async def test_summary_with_turns(self):
        self.memory.record_turn("user", "Hello!", session_id="summary_test")
        self.memory.record_turn("assistant", "Hi there!", session_id="summary_test")
        result = await self._dispatch("memory.summary", session_id="summary_test")
        assert result.is_ok
        assert "Hello!" in result.output


# ── PluginHost ────────────────────────────────────────────────────────────


class TestPluginHost:
    def setup_method(self):
        self.tmpdir = Path(tempfile.mkdtemp())
        self.memory = MemoryArbiter()
        self.host = PluginHost.create_default(
            memory=self.memory,
            data_dir=self.tmpdir,
        )

    def test_host_contains_all_builtin_tools(self):
        assert "filesystem.read" in self.host
        assert "filesystem.write" in self.host
        assert "filesystem.list" in self.host
        assert "filesystem.exists" in self.host
        assert "filesystem.delete" in self.host
        assert "system.run" in self.host
        assert "system.env" in self.host
        assert "memory.search" in self.host
        assert "memory.record_fact" in self.host
        assert "memory.summary" in self.host

    def test_total_tool_count(self):
        assert len(self.host) == 10

    def test_tool_schemas_are_openai_compatible(self):
        schemas = self.host.tool_schemas()
        assert len(schemas) == 10
        for schema in schemas:
            assert "name" in schema
            assert "description" in schema
            assert "parameters" in schema

    async def test_host_dispatch_filesystem_exists(self):
        result = await self.host.dispatch(
            ToolCall(tool_name="filesystem.exists", arguments={"path": str(self.tmpdir)})
        )
        assert result.is_ok
        assert result.output["is_dir"] is True

    async def test_host_dispatch_unknown_returns_denied(self):
        result = await self.host.dispatch(ToolCall(tool_name="no.such.tool"))
        assert result.status == ToolStatus.DENIED

    def test_list_tools_by_plugin(self):
        fs_tools = self.host.list_tools(plugin="filesystem")
        assert len(fs_tools) == 5

    def test_get_definition(self):
        defn = self.host.get_definition("memory.search")
        assert defn is not None
        assert defn.plugin == "memory"
