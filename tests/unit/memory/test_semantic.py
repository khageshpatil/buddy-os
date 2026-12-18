"""Tests for buddy.memory.semantic — Semantic Memory Engine."""

from __future__ import annotations

from pathlib import Path

from buddy.memory.semantic import SemanticMemoryEngine
from buddy.memory.types import Fact, SearchQuery


class TestSemanticMemoryEngine:
    def test_add_and_get_fact(self):
        engine = SemanticMemoryEngine()
        fact = Fact(
            subject="User", predicate="prefers", object_val="dark mode", category="preference"
        )
        engine.add_fact(fact)

        retrieved = engine.get_fact(fact.id)
        assert retrieved.statement == "User prefers dark mode"
        assert retrieved.access_count == 1

    def test_contradiction_resolution(self):
        engine = SemanticMemoryEngine()
        fact1 = Fact(subject="User", predicate="prefers_editor", object_val="VS Code")
        engine.add_fact(fact1)

        # Adding updated fact for same subject + predicate overrides existing
        fact2 = Fact(subject="User", predicate="prefers_editor", object_val="Neovim")
        engine.add_fact(fact2, resolve_contradictions=True)

        # Should update existing fact instead of adding duplicate
        facts = engine.list_by_category("general")
        assert len(facts) == 1
        assert facts[0].object_val == "Neovim"

    def test_search_facts(self):
        engine = SemanticMemoryEngine()
        fact1 = Fact(subject="User", predicate="knows", object_val="Python", category="preference")
        fact2 = Fact(subject="User", predicate="dislikes", object_val="Java", category="preference")
        engine.add_fact(fact1)
        engine.add_fact(fact2)

        results = engine.search(SearchQuery(query="knows Python"))
        assert len(results) >= 1
        assert results[0].item_id == fact1.id

    def test_list_by_category(self):
        engine = SemanticMemoryEngine()
        engine.add_fact(Fact(subject="A", predicate="B", object_val="C", category="preference"))
        engine.add_fact(Fact(subject="X", predicate="Y", object_val="Z", category="world_fact"))

        prefs = engine.list_by_category("preference")
        assert len(prefs) == 1
        assert prefs[0].subject == "A"

    def test_file_persistence(self, tmp_path: Path):
        engine = SemanticMemoryEngine(data_dir=tmp_path)
        fact = Fact(subject="User", predicate="likes", object_val="Coffee")
        engine.add_fact(fact)

        new_engine = SemanticMemoryEngine(data_dir=tmp_path)
        retrieved = new_engine.get_fact(fact.id)
        assert retrieved.object_val == "Coffee"
