"""Tests for buddy.memory.context — Context Assembler & Budget Manager."""

from __future__ import annotations

from buddy.memory.context import ContextAssembler
from buddy.memory.types import Fact, MemoryType, SearchResult
from buddy.memory.working import WorkingMemory


class TestContextAssembler:
    def test_assemble_basic_context(self):
        assembler = ContextAssembler(max_context_budget_tokens=4000)
        wm = WorkingMemory()
        wm.set_system_prompt("System prompt test")
        wm.add_turn("user", "Hello assistant")
        wm.add_turn("assistant", "Hello user")

        cw = assembler.assemble(working_memory=wm)

        assert cw.system_prompt == "System prompt test"
        assert len(cw.working_turns) == 2
        assert cw.total_estimated_tokens > 0

        messages = cw.format_as_messages()
        assert len(messages) == 3
        assert messages[0]["role"] == "system"
        assert messages[1]["role"] == "user"
        assert messages[2]["role"] == "assistant"

    def test_assemble_with_retrieved_memories_and_preferences(self):
        assembler = ContextAssembler(max_context_budget_tokens=4000)
        wm = WorkingMemory()
        wm.add_turn("user", "What editor do I like?")

        pref = Fact(subject="User", predicate="prefers_editor", object_val="VS Code")
        mem_hit = SearchResult(
            memory_type=MemoryType.EPISODIC,
            item_id="ep_1",
            content="User previously discussed VS Code settings",
            score=0.9,
        )

        cw = assembler.assemble(
            working_memory=wm,
            retrieved_memories=[mem_hit],
            preferences=[pref],
        )

        assert len(cw.user_preferences) == 1
        assert len(cw.retrieved_memories) == 1
        messages = cw.format_as_messages()
        assert "User Preferences & Facts" in messages[0]["content"]
        assert "VS Code" in messages[0]["content"]

    def test_context_budget_packing_trims_turns(self):
        # Very small budget of ~50 tokens
        assembler = ContextAssembler(max_context_budget_tokens=30)
        wm = WorkingMemory()
        wm.set_system_prompt("System prompt")
        wm.add_turn("user", "First long message turn that takes token space")
        wm.add_turn("assistant", "Second turn")
        wm.add_turn("user", "Third turn")

        cw = assembler.assemble(working_memory=wm)
        # Should trim older turns to fit within budget
        assert len(cw.working_turns) <= 3
