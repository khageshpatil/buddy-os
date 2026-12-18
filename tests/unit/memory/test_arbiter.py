"""Tests for buddy.memory.arbiter — Memory Arbiter Facade."""

from __future__ import annotations

from buddy.memory.arbiter import MemoryArbiter
from buddy.memory.types import SearchQuery


class TestMemoryArbiter:
    def test_record_turn_and_archive_to_episode(self):
        arbiter = MemoryArbiter()
        arbiter.record_turn("user", "Hello Buddy", session_id="s1")
        arbiter.record_turn("assistant", "Hello! How can I help you today?", session_id="s1")

        wm = arbiter.get_working_memory("s1")
        assert len(wm.turns) == 2

        # Archive working memory to episode
        ep = arbiter.archive_session_to_episode("s1", summary="Greeting conversation")
        assert ep.summary == "Greeting conversation"
        assert len(ep.turns) == 2

        # Working memory turns should now be cleared
        assert len(wm.turns) == 0

        # Episode can be retrieved from episodic memory
        ep_retrieved = arbiter.episodic.get_episode(ep.id)
        assert ep_retrieved.session_id == "s1"

    def test_remember_fact_contradiction_resolution(self):
        arbiter = MemoryArbiter()
        f1 = arbiter.remember_fact("User", "prefers", "Python", category="preference")
        assert f1.object_val == "Python"

        f2 = arbiter.remember_fact("User", "prefers", "Rust", category="preference")
        assert f2.object_val == "Rust"

        prefs = arbiter.semantic.list_by_category("preference")
        assert len(prefs) == 1
        assert prefs[0].object_val == "Rust"

    def test_unified_search(self):
        arbiter = MemoryArbiter()
        arbiter.remember_fact("User", "works_at", "Acme Corp", category="user_fact")
        arbiter.archive_session_to_episode("s1", summary="Discussed Acme Corp software deployment")

        results = arbiter.search(SearchQuery(query="Acme Corp"))
        assert len(results) >= 2

    def test_assemble_context(self):
        arbiter = MemoryArbiter()
        arbiter.remember_fact("User", "prefers", "TypeScript", category="preference")
        arbiter.record_turn("user", "Write a function", session_id="s1")

        cw = arbiter.assemble_context(session_id="s1", query_text="TypeScript function")
        assert len(cw.user_preferences) == 1
        assert len(cw.working_turns) == 1
        messages = cw.format_as_messages()
        assert len(messages) == 2
        assert "TypeScript" in messages[0]["content"]

    def test_clear_all(self):
        arbiter = MemoryArbiter()
        arbiter.remember_fact("User", "likes", "Coffee")
        arbiter.record_turn("user", "hi")
        arbiter.clear_all()

        assert len(arbiter.semantic.list_by_category("general")) == 0
        wm = arbiter.get_working_memory("default_session")
        assert len(wm.turns) == 0
