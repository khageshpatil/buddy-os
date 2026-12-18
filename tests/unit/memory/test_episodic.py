"""Tests for buddy.memory.episodic — Episodic Memory Engine."""

from __future__ import annotations

from pathlib import Path

import pytest

from buddy.kernel.errors import MemoryNotFoundError
from buddy.memory.episodic import EpisodicMemoryEngine
from buddy.memory.types import Episode, SearchQuery, Turn


class TestEpisodicMemoryEngine:
    def test_save_and_get_episode(self):
        engine = EpisodicMemoryEngine()
        ep = Episode(
            summary="User asked about Python packaging",
            turns=[Turn("user", "How do I build pyproject.toml?")],
            session_id="s1",
            tags=["python", "build"],
        )
        engine.save_episode(ep)

        retrieved = engine.get_episode(ep.id)
        assert retrieved.summary == ep.summary
        assert len(retrieved.turns) == 1
        assert "python" in retrieved.tags

    def test_get_nonexistent_raises(self):
        engine = EpisodicMemoryEngine()
        with pytest.raises(MemoryNotFoundError):
            engine.get_episode("ep_missing")

    def test_search_episodes(self):
        engine = EpisodicMemoryEngine()
        ep1 = Episode(summary="Discussion about PostgreSQL database setup", tags=["db"])
        ep2 = Episode(summary="Debugging asyncio event loop deadlock", tags=["python"])
        engine.save_episode(ep1)
        engine.save_episode(ep2)

        results = engine.search(SearchQuery(query="PostgreSQL database"))
        assert len(results) >= 1
        assert results[0].item_id == ep1.id

    def test_list_by_session(self):
        engine = EpisodicMemoryEngine()
        ep1 = Episode(summary="Session 1 part 1", session_id="sess_A")
        ep2 = Episode(summary="Session 1 part 2", session_id="sess_A")
        ep3 = Episode(summary="Session 2 part 1", session_id="sess_B")
        engine.save_episode(ep1)
        engine.save_episode(ep2)
        engine.save_episode(ep3)

        sess_a_eps = engine.list_by_session("sess_A")
        assert len(sess_a_eps) == 2

    def test_file_persistence(self, tmp_path: Path):
        engine = EpisodicMemoryEngine(data_dir=tmp_path)
        ep = Episode(summary="Persistent episode test")
        engine.save_episode(ep)

        # Create new instance with same data_dir
        new_engine = EpisodicMemoryEngine(data_dir=tmp_path)
        retrieved = new_engine.get_episode(ep.id)
        assert retrieved.summary == "Persistent episode test"
