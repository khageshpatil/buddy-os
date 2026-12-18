"""Claude Code task manager: lifecycle, voice approvals, cancel. No Claude calls."""

from __future__ import annotations

import asyncio
from typing import ClassVar

import pytest

pytest.importorskip("claude_agent_sdk")

from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock, ToolUseBlock
from claude_agent_sdk.types import PermissionResultAllow

import buddy.voice.worker as worker_mod

pytestmark = pytest.mark.unit

CFG = {
    "model": "claude-opus-5-5",
    "default_project_dir": ".",
    "permission_mode": "acceptEdits",
    "max_turns": 5,
    "approval_timeout_seconds": 5,
    "auto_approve_bash_prefixes": ["git status"],
}


class FakeClient:
    """Replays real SDK message objects instead of running Claude Code."""

    decisions: ClassVar[list[str]] = []

    def __init__(self, options):
        self.options = options

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def query(self, prompt: str):
        self.prompt = prompt

    async def receive_response(self):
        yield AssistantMessage(content=[TextBlock("Looking at the repo.")], model="fake")
        for cmd in ("git status", "npm install left-pad"):
            yield AssistantMessage(
                content=[ToolUseBlock("t", "Bash", {"command": cmd})], model="fake"
            )
            r = await self.options.can_use_tool("Bash", {"command": cmd}, None)
            FakeClient.decisions.append(
                f"{cmd}:{'allow' if isinstance(r, PermissionResultAllow) else 'deny'}"
            )
        if "slow" in self.prompt:
            await asyncio.sleep(30)
        yield ResultMessage(
            subtype="success",
            duration_ms=1,
            duration_api_ms=1,
            is_error=False,
            num_turns=3,
            session_id="sess-1",
            total_cost_usd=0.0,
            result="Installed left-pad; tests pass.",
        )


@pytest.fixture
def worker(monkeypatch, tmp_path):
    monkeypatch.setattr(worker_mod, "ClaudeSDKClient", FakeClient)
    FakeClient.decisions = []
    spoken: list[str] = []

    async def notify(text: str):
        spoken.append(text)
        if text.startswith("[approval needed]"):
            task_id = int(text.split("Task ", 1)[1].split()[0])
            w.answer_approval(task_id, "deny" not in text)

    w = worker_mod.ClaudeCodeWorker({**CFG, "default_project_dir": str(tmp_path)}, notify=notify)
    w.spoken = spoken
    return w


async def test_task_runs_in_background_and_reports(worker):
    task = worker.start("add left-pad")
    assert worker.status(task.id)[0]["status"] == "running"
    await task.runner
    assert task.status == "done"
    assert task.session_id == "sess-1"
    assert any(s.startswith("[task update] Task 1 done") for s in worker.spoken)


async def test_safe_command_runs_risky_one_asks(worker):
    await worker.start("add left-pad").runner
    assert FakeClient.decisions == ["git status:allow", "npm install left-pad:allow"]
    assert any("[approval needed]" in s and "npm install" in s for s in worker.spoken)


async def test_cancel_stops_a_running_task(worker):
    task = worker.start("slow task")
    await asyncio.sleep(0.1)
    assert await worker.cancel(task.id)
    await asyncio.sleep(0.05)
    assert task.status == "cancelled"


def test_project_name_resolves_case_insensitively(worker, tmp_path):
    (tmp_path / "BetterDev").mkdir()
    assert worker._resolve_dir("betterdev").endswith("BetterDev")
    assert worker._resolve_dir("nope") == str(tmp_path)


@pytest.mark.parametrize(
    ("cmd", "safe"),
    [
        ("git status", True),
        ("git status && rm -rf x", False),
        ("rm -rf build", False),
        ("git status > f", False),
    ],
)
def test_safe_command_rules(cmd, safe):
    assert worker_mod._is_safe_command(cmd, CFG["auto_approve_bash_prefixes"]) is safe


LEAN_CFG = {
    **CFG,
    "model": "claude-sonnet-5-5",
    "deep_model": "claude-opus-5-5",
    "effort": "medium",
    "lean": True,
    "tools": ["Read", "Bash"],
    "max_budget_usd": 3.0,
}


def test_lean_worker_is_isolated_and_small(tmp_path):
    w = worker_mod.ClaudeCodeWorker({**LEAN_CFG, "default_project_dir": str(tmp_path)}, notify=None)
    o = w._options(worker_mod.Task(1, "x", str(tmp_path)), None)
    assert isinstance(o.system_prompt, str)
    assert str(tmp_path) in o.system_prompt
    assert o.tools == ["Read", "Bash"]
    assert o.setting_sources == []  # none of the user's plugins, hooks, CLAUDE.md
    assert o.strict_mcp_config is True
    assert o.max_budget_usd == 3.0
    assert o.effort == "medium"
    assert o.allowed_tools == ["Read"]  # only read-only tools that are actually enabled


def test_full_mode_keeps_claude_code_preset(tmp_path):
    cfg = {**LEAN_CFG, "lean": False, "default_project_dir": str(tmp_path)}
    w = worker_mod.ClaudeCodeWorker(cfg, notify=None)
    o = w._options(worker_mod.Task(1, "x", str(tmp_path)), None)
    assert o.system_prompt["preset"] == "claude_code"
    assert not o.tools
    assert o.setting_sources == []


def test_project_settings_opt_in(tmp_path):
    cfg = {**LEAN_CFG, "project_settings": True, "default_project_dir": str(tmp_path)}
    w = worker_mod.ClaudeCodeWorker(cfg, notify=None)
    assert w._options(worker_mod.Task(1, "x", str(tmp_path)), None).setting_sources == ["project"]


async def test_deep_flag_picks_the_strong_model(worker):
    worker.cfg.update(LEAN_CFG, default_project_dir=worker.cfg["default_project_dir"])
    normal = worker.start("a")
    deep = worker.start("b", deep=True)
    assert (normal.model, deep.model) == ("claude-sonnet-5-5", "claude-opus-5-5")
    assert worker.status(deep.id)[0]["model"] == "claude-opus-5-5"
    await asyncio.gather(normal.runner, deep.runner)


def test_shipped_voice_toml_is_lean_and_parses():
    from pathlib import Path

    import tomllib

    cfg = tomllib.loads((Path(worker_mod.__file__).parent / "voice.toml").read_text("utf-8"))
    w, turns = cfg["worker"], cfg["turns"]
    assert w["lean"] is True and w["model"].startswith("claude-")
    assert w["max_turns"] <= 40 and w["max_budget_usd"] > 0
    assert 0.5 <= turns["smart_turn_max_silence"] <= 2.0
