"""Tests for buddy.memory.working — Working Memory Engine."""

from __future__ import annotations

import pytest

from buddy.config import get_settings
from buddy.kernel.errors import WorkingMemoryOverflowError
from buddy.logging import configure_logging
from buddy.memory.working import Turn, WorkingMemory


@pytest.fixture(autouse=True)
def _setup():
    get_settings.cache_clear()
    configure_logging()
    yield
    get_settings.cache_clear()


class TestTurn:
    def test_turn_creation(self):
        t = Turn(role="user", content="Hello world", tokens=3)
        assert t.role == "user"
        assert t.content == "Hello world"
        assert t.tokens == 3
        assert t.turn_id.startswith("turn_")

    def test_turn_dict_serialization(self):
        t = Turn(role="assistant", content="Hi there!")
        d = t.to_dict()
        restored = Turn.from_dict(d)
        assert restored.role == "assistant"
        assert restored.content == "Hi there!"
        assert restored.turn_id == t.turn_id


class TestWorkingMemory:
    def test_add_turn_and_token_count(self):
        wm = WorkingMemory(session_id="s1", max_token_limit=1000)
        t1 = wm.add_turn("user", "Hello computer")
        t2 = wm.add_turn("assistant", "Hello human")

        assert len(wm.turns) == 2
        assert wm.turns[0].content == "Hello computer"
        assert wm.turns[1].content == "Hello human"
        assert wm.current_token_count > 0

    def test_auto_eviction_on_overflow(self):
        # Small limit of 10 tokens
        wm = WorkingMemory(session_id="s1", max_token_limit=15)

        wm.add_turn("user", "This is a medium length sentence for testing")
        assert len(wm.turns) == 1

        # Adding another long sentence exceeds 15 tokens -> auto evicts oldest non-system
        wm.add_turn("user", "Another sentence that will trigger auto eviction")
        assert len(wm.turns) == 1
        assert wm.turns[0].content == "Another sentence that will trigger auto eviction"

    def test_no_auto_evict_raises_overflow(self):
        wm = WorkingMemory(session_id="s1", max_token_limit=10)
        wm.add_turn("user", "Initial short msg")

        with pytest.raises(WorkingMemoryOverflowError):
            wm.add_turn(
                "user", "Very long text that easily breaches token budget", auto_evict=False
            )

    def test_scratchpad_kv(self):
        wm = WorkingMemory()
        wm.set_scratchpad("counter", 42)
        assert wm.get_scratchpad("counter") == 42
        wm.delete_scratchpad("counter")
        assert wm.get_scratchpad("counter") is None

    def test_dict_serialization(self):
        wm = WorkingMemory(session_id="sess_123")
        wm.set_system_prompt("Be helpful")
        wm.add_turn("user", "Hi")
        wm.set_scratchpad("mode", "strict")

        d = wm.to_dict()
        restored = WorkingMemory.from_dict(d)

        assert restored.session_id == "sess_123"
        assert restored.system_prompt == "Be helpful"
        assert len(restored.turns) == 1
        assert restored.get_scratchpad("mode") == "strict"
