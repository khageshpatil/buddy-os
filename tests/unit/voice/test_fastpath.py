"""Local answers: no Claude, no pipeline. Narrow on purpose, so most of these check what must NOT match."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from types import SimpleNamespace
from typing import ClassVar

import pytest

pytest.importorskip("claude_agent_sdk")

import buddy.voice.worker as worker_mod
from buddy.voice import fastpath
from buddy.voice.events import EventBus

pytestmark = pytest.mark.unit

APPS = {"notepad": "notepad.exe"}
NOW = lambda: datetime(2026, 12, 18, 15, 5)  # noqa: E731  Friday


class FakeWorker:
    def __init__(self):
        self.tasks: dict[int, worker_mod.Task] = {}
        self.answers: list[tuple[int, bool]] = []
        self.cancelled: list[int] = []

    def add(self, status="running", approval=False, **kw):
        t = worker_mod.Task(len(self.tasks) + 1, "do it", ".", status=status, **kw)
        if approval:
            fut = asyncio.get_running_loop().create_future()
            t.approval = worker_mod.PendingApproval("Bash", "run the command npm install", fut)
            t.status = "needs_approval"
        self.tasks[t.id] = t
        return t

    def answer_approval(self, task_id, approve):
        self.answers.append((task_id, approve))
        return True

    async def cancel(self, task_id):
        self.cancelled.append(task_id)
        return True


async def ask(text, worker=None, opened=None):
    opened = opened if opened is not None else []

    def opener(target, apps):
        opened.append(target)
        return True

    return await fastpath.route(
        text, name="Buddy", worker=worker or FakeWorker(), apps=APPS, opener=opener, now=NOW
    )


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Hey Buddy, what time is it?", "time"),
        ("what's the time", "time"),
        ("Hey Buddy what day is it today", "date"),
        ("thanks", "thanks"),
        ("Thank you, Buddy.", "thanks"),
        ("Hey Buddy.", "wake"),
        ("hey, buddy", "wake"),
        ("Hey Buddy, open notepad", "open"),
        ("open youtube.com", "open"),
    ],
)
async def test_simple_commands_answer_locally(text, kind):
    fast = await ask(text)
    assert fast is not None and fast.kind == kind


async def test_the_answers_are_right():
    assert (await ask("what time is it")).say == "It's 3:05 PM."
    assert (await ask("what's the date")).say == "Today is Friday, December 18th."


@pytest.mark.parametrize(
    "text",
    [
        "what time is the meeting",
        "what time does the store close",
        "open the pull request for me",
        "open youtube",  # no .com: Claude knows what to do
        "open notepad and write a poem",
        "thanks, now fix the bug",
        "how's it going",  # a greeting, not a status request
        "cancel my subscription to netflix",
        "yes",  # nothing is waiting for approval
        "tell me a joke",
        "[task update] Task 1 done",
        "",
    ],
)
async def test_everything_else_goes_to_claude(text):
    assert await ask(text) is None


async def test_yes_and_no_only_work_while_one_approval_is_pending():
    w = FakeWorker()
    t = w.add(approval=True)
    fast = await ask("Hey Buddy, yes", w)
    assert fast.kind == "approve" and w.answers == [(t.id, True)]
    assert "approval for task 1 was granted" in fast.note
    assert (await ask("no", w)).kind == "deny" and w.answers[-1] == (t.id, False)


@pytest.mark.parametrize(
    "text", ["okay", "sure", "yes but only the tests", "maybe", "hmm yeah I guess"]
)
async def test_an_unclear_answer_is_never_an_approval(text):
    w = FakeWorker()
    w.add(approval=True)
    assert await ask(text, w) is None
    assert w.answers == []


async def test_two_pending_approvals_are_ambiguous():
    w = FakeWorker()
    w.add(approval=True)
    w.add(approval=True)
    assert await ask("yes", w) is None and w.answers == []


async def test_cancel_needs_exactly_one_running_task():
    w = FakeWorker()
    assert (await ask("cancel the task", w)).say == "Nothing is running."
    t = w.add()
    assert (await ask("cancel the task", w)).kind == "cancel" and w.cancelled == [t.id]
    w.add()
    assert await ask("cancel it", w) is None  # which one? Claude asks


async def test_status_reports_running_then_last_finished():
    w = FakeWorker()
    assert "Nothing is running" in (await ask("how's the task going", w)).say
    t = w.add(last_activity="read README.md", started=time.monotonic() - 42)
    say = (await ask("what's the status", w)).say
    assert "Task 1 has been running for 42 seconds" in say and "read README.md" in say
    t.status, t.result = "done", "Added the tests."
    say = (await ask("is the task done yet", w)).say
    assert say == "Task 1 done. Added the tests."


async def test_unknown_open_target_is_not_opened():
    opened: list[str] = []
    assert await ask("open the settings", opened=opened) is None
    assert opened == []


def test_strip_wake():
    assert fastpath.strip_wake("Hey, Buddy, what time is it?", "Buddy") == "what time is it?"
    assert fastpath.strip_wake("okay buddy open notepad", "Buddy") == "open notepad"
    assert fastpath.strip_wake("buddy", "Buddy") == ""


# ---- spoken task news ----------------------------------------------------------------------------


def test_notice_is_a_string_that_carries_what_to_say():
    n = worker_mod.Notice("[task update] Task 1 done", spoken="Task 1 is done.")
    assert n.startswith("[task update]") and n.spoken == "Task 1 is done."
    assert worker_mod.Notice("plain").spoken is None


def test_results_are_made_safe_to_read_aloud():
    t = worker_mod.Task(
        2,
        "x",
        ".",
        status="done",
        result="**Fixed** the `bug` in [auth](http://x.y). " + "More. " * 120,
    )
    spoken = worker_mod._spoken_outcome(t)
    assert spoken.startswith("Task 2 is done. Fixed the bug in auth.")
    assert "*" not in spoken and "`" not in spoken and "http" not in spoken
    assert len(spoken) < 460


def test_failures_and_cancellations():
    failed = worker_mod.Task(3, "x", ".", status="failed", result="error_max_turns")
    assert worker_mod._spoken_outcome(failed) == "Task 3 failed: it ran out of steps"
    assert worker_mod._spoken_outcome(worker_mod.Task(4, "x", ".", status="cancelled")) is None


def test_commands_are_read_aloud_only_when_short_and_plain():
    act = worker_mod._spoken_action
    assert (
        act("Bash", {"command": "npm install left-pad"}) == "run the command npm install left-pad"
    )
    long = act("Bash", {"command": "cd /d/Projects/Buddy_OS/src && wc -l *.py && cat voice.toml"})
    assert long.startswith("run a longer command that starts with cd /d/Projects/Buddy_OS/src")
    assert act("Edit", {"file_path": "C:/x/app.py"}) == "edit the file app.py"


async def test_announcer_speaks_directly_and_briefs_claude():
    from pipecat.frames.frames import LLMMessagesAppendFrame, TTSSpeakFrame

    from buddy.voice.app import Announcer

    queued, notes = [], []
    state = SimpleNamespace(idle=lambda: True)
    a = Announcer(state, lambda: None, direct=True)
    a.pipeline = SimpleNamespace(queue_frames=lambda frames: _collect(queued, frames))
    a.brain = SimpleNamespace(note=lambda n, said=None: notes.append((n, said)))
    await a.notify(
        worker_mod.Notice("[task update] Task 1 done", spoken="Task 1 is done. All good.")
    )
    await a.notify("[task update] a plain one")  # no spoken text: still goes through Claude
    runner = asyncio.create_task(a.run())
    await asyncio.sleep(0.2)
    runner.cancel()
    assert (
        isinstance(queued[0][0], TTSSpeakFrame) and queued[0][0].text == "Task 1 is done. All good."
    )
    assert isinstance(queued[1][0], LLMMessagesAppendFrame)
    assert notes == [
        (
            'You already told the user, out loud: "Task 1 is done. All good."',
            "Task 1 is done. All good.",
        )
    ]


async def _collect(into, frames):
    into.append(frames)


async def test_direct_announcements_can_be_switched_off():
    from pipecat.frames.frames import LLMMessagesAppendFrame

    from buddy.voice.app import Announcer

    queued = []
    a = Announcer(SimpleNamespace(idle=lambda: True), lambda: None, direct=False)
    a.pipeline = SimpleNamespace(queue_frames=lambda frames: _collect(queued, frames))
    await a.notify(worker_mod.Notice("[task update] x", spoken="said"))
    runner = asyncio.create_task(a.run())
    await asyncio.sleep(0.2)
    runner.cancel()
    assert isinstance(queued[0][0], LLMMessagesAppendFrame)


def test_event_bus_buffers_and_never_blocks():
    bus = EventBus(keep=3)
    q = bus.subscribe(maxsize=1)
    for i in range(5):
        bus.emit(
            "route", i=i
        )  # the second one overflows the 1-slot queue: dropped subscriber, no exception
    assert [e["i"] for e in bus.history("route")] == [2, 3, 4]
    assert q.qsize() == 1


# ---- the brain, with the real pipecat frames and a Claude that must not be called --------------


class ForbiddenClaude:
    queries: ClassVar[list[str]] = []

    def __init__(self, options):
        self.options = options

    async def connect(self):
        pass

    async def disconnect(self):
        pass

    async def interrupt(self):
        pass

    async def query(self, text):
        ForbiddenClaude.queries.append(text)
        raise AssertionError("the fast-path should not have called Claude")

    async def receive_response(self):
        return
        yield


async def _run_brain(monkeypatch, text, worker=None, opened=None):
    from pipecat.frames.frames import LLMContextFrame, LLMTextFrame
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.tests.utils import SleepFrame, run_test

    import buddy.voice.brain as brain_mod

    monkeypatch.setattr(brain_mod, "ClaudeSDKClient", ForbiddenClaude)
    ForbiddenClaude.queries = []
    opened = opened if opened is not None else []
    brain = brain_mod.ClaudeCodeBrain(
        {"model": "claude-haiku-5-5", "effort": "low"},
        "Buddy",
        worker or FakeWorker(),
        APPS,
        lambda t, a: opened.append(t) or True,
    )
    frame = LLMContextFrame(context=LLMContext(messages=[{"role": "user", "content": text}]))
    down, _ = await run_test(brain, frames_to_send=[frame, SleepFrame(sleep=0.5)], start_timeout=5)
    return "".join(f.text for f in down if isinstance(f, LLMTextFrame)), brain


async def test_brain_answers_locally_without_calling_claude(monkeypatch):
    from buddy.voice.events import bus

    before = len(bus.history("route"))
    said, _ = await _run_brain(monkeypatch, "Hey Buddy, what time is it?")
    assert said.startswith("It's ") and ForbiddenClaude.queries == []
    # the event must really be emitted (a TypeError here used to be swallowed after the speech was queued)
    routes = bus.history("route")[before:]
    assert [(r["path"], r["via"]) for r in routes] == [("fast", "time")]


async def test_brain_opens_an_app_without_calling_claude(monkeypatch):
    opened: list[str] = []
    said, _ = await _run_brain(monkeypatch, "open notepad", opened=opened)
    assert said == "Opening notepad." and opened == ["notepad"] and ForbiddenClaude.queries == []


async def test_a_bug_in_the_fast_path_falls_back_to_claude(monkeypatch):
    async def boom(*a, **k):
        raise RuntimeError("bug")

    import buddy.voice.brain as brain_mod

    monkeypatch.setattr(brain_mod, "fast_route", boom)
    await _run_brain(monkeypatch, "what time is it")  # the stand-in refuses; pipecat logs and moves on
    assert ForbiddenClaude.queries == ["what time is it"]  # but the question did reach Claude
