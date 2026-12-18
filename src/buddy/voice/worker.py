"""Background Claude Code worker.

The voice loop never waits on Claude Code. A task is started, the voice side gets
an id back in milliseconds, and the task runs here through the Claude Agent SDK
(the Claude Code harness as a library). When it needs approval or finishes, the
worker calls `notify(...)`, which the voice side turns into speech.
"""

from __future__ import annotations

import asyncio
import itertools
import os
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)
from claude_agent_sdk.types import (
    PermissionResultAllow,
    PermissionResultDeny,
    ToolPermissionContext,
)

from buddy.voice.events import bus

Notify = Callable[[str], Awaitable[None]]


class Notice(str):
    """The text Claude gets about a task event, plus (`spoken`) what Buddy can say aloud as it is.

    A plain str to everything that only wants the text, so notifiers written before this still work.
    """

    spoken: str | None

    def __new__(cls, text: str, spoken: str | None = None):
        obj = super().__new__(cls, text)
        obj.spoken = spoken
        return obj


# The worker's whole system prompt (voice.toml `lean = true`). Claude Code's own preset plus every tool
# schema costs ~25k tokens on every model call; this plus a few tools costs ~7k. Measured 2026-12-18.
LEAN_PROMPT = """\
You are the hands of a voice assistant on the user's Windows PC, running headless. Nobody is watching a
terminal and you cannot ask questions mid-task: make reasonable assumptions, note them, and keep going.
Working folder: {cwd}. The Bash tool runs Git Bash on Windows.

Work efficiently, every tool call is paid for: use Grep and Glob to find things instead of reading whole files,
don't re-read files you already have, run independent tool calls together, make the smallest change that does the
job, and check it with a quick test or run when there is one.

Your final message is read aloud, so end with a short plain summary (one to three sentences, no markdown, no
code, no long paths) of what you did and anything the user must decide or check."""

# Appended to Claude Code's own system prompt when `lean = false`.
VOICE_APPEND = """\
You are running headless as the hands of a voice assistant. Nobody is watching a
terminal and you cannot ask questions mid-task: make reasonable assumptions, note
them, and keep going. Your final message is read aloud, so end with a short plain
summary (one to three sentences, no markdown, no code, no long paths) of what you
did and anything the user must decide or check."""

# Built-in tools a lean worker gets (voice.toml `tools` overrides). Each one costs schema tokens per call.
DEFAULT_TOOLS = ["Read", "Grep", "Glob", "Edit", "Write", "Bash", "WebSearch", "WebFetch"]

# Tools that only read are approved without asking.
READ_ONLY_TOOLS = ["Read", "Glob", "Grep", "WebSearch", "WebFetch", "TodoWrite"]


@dataclass
class PendingApproval:
    tool_name: str
    summary: str
    future: asyncio.Future[bool]


@dataclass
class Task:
    id: int
    instructions: str
    cwd: str
    model: str = ""
    status: str = "running"  # running | needs_approval | done | failed | cancelled
    started: float = field(default_factory=time.monotonic)
    finished: float | None = None
    last_activity: str = "starting up"
    result: str | None = None
    cost_usd: float | None = None
    session_id: str | None = None
    approval: PendingApproval | None = None
    runner: asyncio.Task | None = None

    def summary(self) -> dict[str, Any]:
        end = self.finished or time.monotonic()
        out: dict[str, Any] = {
            "task_id": self.id,
            "status": self.status,
            "seconds": round(end - self.started),
            "doing": self.last_activity,
            "model": self.model,
            "instructions": _clip(self.instructions, 160),
        }
        if self.approval:
            out["waiting_for_approval_of"] = self.approval.summary
        if self.result:
            out["result"] = _clip(self.result, 1200)
        return out


class ClaudeCodeWorker:
    def __init__(self, cfg: dict[str, Any], notify: Notify):
        self.cfg = cfg
        self.notify = notify
        self.tasks: dict[int, Task] = {}
        self._ids = itertools.count(1)

    # ---- called by the voice tools -------------------------------------------------

    def start(
        self,
        instructions: str,
        project_dir: str = "",
        resume_from: int | None = None,
        deep: bool = False,
    ) -> Task:
        """`deep` runs the task on the stronger (and much more expensive) model, voice.toml `deep_model`."""
        cwd = self._resolve_dir(project_dir)
        model = (self.cfg.get("deep_model") if deep else None) or self.cfg["model"]
        task = Task(id=next(self._ids), instructions=instructions, cwd=cwd, model=model)
        session = None
        if resume_from and (prev := self.tasks.get(resume_from)):
            session = prev.session_id
            task.cwd = prev.cwd
        self.tasks[task.id] = task
        bus.emit(
            "task", id=task.id, status="running", model=model, cwd=task.cwd,
            instructions=_clip(instructions, 300),
        )  # fmt: skip
        task.runner = asyncio.create_task(self._run(task, session))
        return task

    def status(self, task_id: int | None = None) -> list[dict[str, Any]]:
        if task_id:
            t = self.tasks.get(task_id)
            return [t.summary()] if t else []
        # Running ones first, then the three most recent finished ones.
        running = [t for t in self.tasks.values() if t.status in ("running", "needs_approval")]
        done = [t for t in self.tasks.values() if t not in running][-3:]
        return [t.summary() for t in running + done]

    async def cancel(self, task_id: int) -> bool:
        t = self.tasks.get(task_id)
        if not t or not t.runner or t.runner.done():
            return False
        t.status = "cancelled"
        t.runner.cancel()
        return True

    def answer_approval(self, task_id: int, approve: bool) -> bool:
        t = self.tasks.get(task_id)
        if not t or not t.approval or t.approval.future.done():
            return False
        t.approval.future.set_result(approve)
        return True

    # ---- internals -----------------------------------------------------------------

    def _resolve_dir(self, project_dir: str) -> str:
        root = Path(os.path.expanduser(self.cfg["default_project_dir"]))
        if not project_dir:
            return str(root)
        p = Path(os.path.expanduser(project_dir))
        if not p.is_absolute():
            # "BetterDev" -> <root>/BetterDev, matching case-insensitively.
            for child in root.iterdir() if root.is_dir() else []:
                if child.is_dir() and child.name.lower() == project_dir.lower():
                    return str(child)
            p = root / project_dir
        return str(p if p.is_dir() else root)

    def _options(self, task: Task, resume: str | None) -> ClaudeAgentOptions:
        async def can_use_tool(name: str, data: dict[str, Any], ctx: ToolPermissionContext):
            return await self._approve(task, name, data)

        lean = self.cfg.get("lean", True)
        system_prompt: Any = (
            LEAN_PROMPT.format(cwd=task.cwd)
            if lean
            else {"type": "preset", "preset": "claude_code", "append": VOICE_APPEND}
        )
        tools = list(self.cfg.get("tools", DEFAULT_TOOLS)) if lean else None
        extra: dict[str, Any] = {}
        if tools is not None:
            extra["tools"] = tools
        if budget := self.cfg.get("max_budget_usd"):
            extra["max_budget_usd"] = float(budget)
        if effort := self.cfg.get("effort"):
            extra["effort"] = effort
        return ClaudeAgentOptions(
            cwd=task.cwd,
            model=task.model or self.cfg["model"],
            permission_mode=self.cfg["permission_mode"],
            allowed_tools=[t for t in READ_ONLY_TOOLS if tools is None or t in tools],
            disallowed_tools=["AskUserQuestion"],
            system_prompt=system_prompt,
            can_use_tool=can_use_tool,
            max_turns=self.cfg["max_turns"],
            resume=resume,
            # Your own ~/.claude (plugins, hooks, CLAUDE.md, connectors) would be sent with every call and can
            # run hooks. Opt back into the project's own CLAUDE.md and settings with project_settings = true.
            setting_sources=["project"] if self.cfg.get("project_settings") else [],
            strict_mcp_config=True,
            **extra,
        )

    async def _run(self, task: Task, resume: str | None) -> None:
        try:
            async with ClaudeSDKClient(options=self._options(task, resume)) as client:
                await client.query(task.instructions)
                async for msg in client.receive_response():
                    if isinstance(msg, AssistantMessage):
                        for block in msg.content:
                            if isinstance(block, ToolUseBlock):
                                task.last_activity = _describe_tool(block.name, block.input)
                                bus.emit("step", id=task.id, tool=block.name, detail=task.last_activity)
                            elif isinstance(block, TextBlock) and block.text.strip():
                                task.last_activity = _clip(block.text.strip(), 140)
                                bus.emit("step", id=task.id, tool="", detail=task.last_activity)
                    elif isinstance(msg, ResultMessage):
                        task.cost_usd = msg.total_cost_usd
                        task.session_id = msg.session_id
                        if msg.is_error:
                            task.status = "failed"
                            task.result = msg.result or "; ".join(msg.errors or []) or msg.subtype
                        else:
                            task.status = "done"
                            task.result = msg.result or "Finished."
        except asyncio.CancelledError:
            task.status = "cancelled"
            task.finished = time.monotonic()
            return
        except Exception as e:  # surface any SDK / CLI failure to the user by voice
            task.status = "failed"
            task.result = f"{type(e).__name__}: {e}"
        task.finished = time.monotonic()
        if task.status == "running":  # stream ended without a result message
            task.status, task.result = "failed", "Claude Code stopped without a result."
        bus.emit(
            "task",
            id=task.id,
            status=task.status,
            seconds=round(task.finished - task.started),
            model=task.model,
            cost_usd=task.cost_usd,
            result=_clip(task.result or "", 1200),
        )
        await self.notify(
            Notice(
                f"[task update] Task {task.id} {task.status} after "
                f"{round(task.finished - task.started)} seconds. Result: {_clip(task.result or '', 1500)}",
                spoken=_spoken_outcome(task),
            )
        )

    async def _approve(self, task: Task, name: str, data: dict[str, Any]):
        if name == "Bash" and _is_safe_command(
            data.get("command", ""), self.cfg["auto_approve_bash_prefixes"]
        ):
            return PermissionResultAllow(updated_input=data)

        summary = _describe_tool(name, data)
        fut: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        task.approval = PendingApproval(name, summary, fut)
        task.status = "needs_approval"
        bus.emit("task", id=task.id, status="needs_approval", doing=summary)
        await self.notify(
            Notice(
                f"[approval needed] Task {task.id} wants to: {summary}. Ask the user a short yes/no "
                f"question naming the action, then call answer_approval with task_id={task.id}.",
                spoken=f"Task {task.id} wants to {_spoken_action(name, data)}. Should I allow it?",
            )
        )
        try:
            ok = await asyncio.wait_for(fut, timeout=self.cfg["approval_timeout_seconds"])
        except asyncio.TimeoutError:
            ok = False
        finally:
            task.approval = None
            if task.status == "needs_approval":
                task.status = "running"
        if ok:
            return PermissionResultAllow(updated_input=data)
        return PermissionResultDeny(
            message="The user did not approve this action. Find another way or stop and report."
        )


def _is_safe_command(cmd: str, prefixes: list[str]) -> bool:
    c = cmd.strip().lower()
    if any(ch in c for ch in ("&&", "||", ";", "|", ">", "`", "$(")):
        return False  # chained or redirected commands always ask
    return any(c == p.lower().strip() or c.startswith(p.lower()) for p in prefixes)


def _describe_tool(name: str, data: dict[str, Any]) -> str:
    if name == "Bash":
        return f"run the command: {_clip(data.get('command', ''), 120)}"
    if name in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        return f"{'write' if name == 'Write' else 'edit'} the file {Path(str(data.get('file_path', '?'))).name}"
    if name == "Read":
        return f"read {Path(str(data.get('file_path', '?'))).name}"
    if name in ("Grep", "Glob"):
        return f"search for {_clip(str(data.get('pattern', '')), 60)}"
    if name == "WebSearch":
        return f"search the web for {_clip(str(data.get('query', '')), 80)}"
    if name == "WebFetch":
        return f"open {_clip(str(data.get('url', '')), 80)}"
    return f"use the {name} tool"


def _spoken_action(name: str, data: dict[str, Any]) -> str:
    """The action as a person would say it. Long or chained shell commands are summarised, not read out."""
    if name == "Bash":
        cmd = " ".join(str(data.get("command", "")).split())
        if len(cmd) <= 70 and not any(ch in cmd for ch in ("&&", "||", ";", "|", ">", "`", "$(")):
            return f"run the command {cmd}"
        head = cmd[:50].rsplit(" ", 1)[0]
        return f"run a longer command that starts with {head}"
    return _describe_tool(name, data)


_MARKDOWN = re.compile(r"[*_`#>]+|\[([^\]]*)\]\([^)]*\)")


def _speakable(text: str, max_chars: int = 400) -> str:
    """A task's final message, made safe to read aloud: no markdown, at most a few sentences."""
    text = _MARKDOWN.sub(lambda m: m.group(1) or "", text)
    text = " ".join(text.split())
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[: end + 1] if end > 80 else cut.rsplit(" ", 1)[0] + "."


def _spoken_outcome(task: Task) -> str | None:
    if task.status == "cancelled":
        return None
    if task.status == "done":
        return f"Task {task.id} is done. {_speakable(task.result or 'Finished.')}"
    why = (task.result or "").lower()
    if "max_turns" in why:
        reason = "it ran out of steps"
    elif "max_budget" in why:
        reason = "it hit its spending limit"
    else:
        reason = _speakable(task.result or "it stopped without a result", 200)
    return f"Task {task.id} failed: {reason}"


def _clip(text: str, n: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1] + "…"
