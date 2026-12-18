"""Voice layer <-> Buddy OS memory: facts and conversations survive a restart."""

from __future__ import annotations

import pytest

from buddy.voice.memory import ARCHIVE_EVERY, VoiceMemory

pytestmark = pytest.mark.unit


def test_facts_survive_restart_and_reach_the_prompt(tmp_path):
    VoiceMemory(tmp_path).remember("user", "prefers editor", "VS Code", "preference")
    profile = VoiceMemory(tmp_path).profile()
    assert "user prefers editor VS Code" in profile


def test_same_subject_and_relation_replaces_old_fact(tmp_path):
    m = VoiceMemory(tmp_path)
    m.remember("user", "prefers editor", "Vim", "preference")
    m.remember("user", "prefers editor", "VS Code", "preference")
    profile = VoiceMemory(tmp_path).profile()
    assert "VS Code" in profile and "Vim" not in profile


def test_conversation_is_archived_and_recallable_after_restart(tmp_path):
    m = VoiceMemory(tmp_path)
    m.record("user", "Hey Buddy, in BetterDev fix the login test")
    m.record("assistant", "On it.")
    m.archive()
    hits = VoiceMemory(tmp_path).recall("BetterDev login test")
    assert any("BetterDev" in h["memory"] for h in hits)


def test_auto_archive_every_n_turns(tmp_path):
    m = VoiceMemory(tmp_path)
    for i in range(ARCHIVE_EVERY):
        m.record("user", f"message {i}")
    assert m.arbiter.get_working_memory("voice").turns == []
    assert (tmp_path / "episodic_memory.json").exists()


def test_save_conversations_off_keeps_facts_only(tmp_path):
    m = VoiceMemory(tmp_path, save_conversations=False)
    m.record("user", "something private")
    m.archive()
    assert not (tmp_path / "episodic_memory.json").exists()
