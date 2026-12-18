"""Live voice brain on your Claude Code login (uses a little of your Claude plan).

Skipped unless BUDDY_LIVE_TESTS=1. Task manager and app opener are stand-ins, so no
real task runs and nothing opens.
"""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(
        os.getenv("BUDDY_LIVE_TESTS") != "1", reason="set BUDDY_LIVE_TESTS=1 to call Claude"
    ),
]


class StubWorker:
    def __init__(self):
        self.started = []

    def start(self, instructions, project="", resume_from=None):
        self.started.append((instructions, project))
        return SimpleNamespace(id=1, cwd=project)

    def status(self, task_id=None):
        return []

    async def cancel(self, task_id):
        return False

    def answer_approval(self, task_id, approve):
        return False


async def _turn(text: str, memory=None, wait: float = 15):
    from pipecat.frames.frames import LLMContextFrame, LLMTextFrame, TTSSpeakFrame
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.tests.utils import SleepFrame, run_test

    from buddy.voice.app import load_config, use_claude_login_only
    from buddy.voice.brain import ClaudeCodeBrain

    use_claude_login_only()
    cfg = load_config()
    worker, opened = StubWorker(), []
    brain = ClaudeCodeBrain(
        cfg["brain"],
        "Buddy",
        worker,
        cfg["apps"],
        lambda t, a: opened.append(t) or True,
        memory=memory,
    )
    frame = LLMContextFrame(context=LLMContext(messages=[{"role": "user", "content": text}]))
    down, _ = await run_test(brain, frames_to_send=[frame, SleepFrame(sleep=wait)], start_timeout=5)
    spoken = "".join(f.text for f in down if isinstance(f, LLMTextFrame))
    said = [f.text for f in down if isinstance(f, TTSSpeakFrame)]
    return spoken, said, worker.started, opened


async def test_answers_a_question():
    spoken, *_ = await _turn("What's two plus two?")
    assert "4" in spoken or "four" in spoken.lower()


async def test_open_uses_instant_opener():
    _, said, _, opened = await _turn("Open youtube.com please.")
    assert opened and any("Opening" in s for s in said)


async def test_work_is_handed_to_claude_code():
    _, said, tasks, _ = await _turn("In BetterDev, run the tests and tell me which ones fail.")
    assert tasks and tasks[0][1].lower() == "betterdev"
    assert "On it." in said


async def test_remember_writes_buddy_os_memory(tmp_path):
    from buddy.voice.memory import VoiceMemory

    memory = VoiceMemory(tmp_path)
    _, said, _, _ = await _turn("Remember that my favourite editor is VS Code.", memory=memory)
    assert "VS Code" in VoiceMemory(tmp_path).profile()
    assert "Got it." in said
