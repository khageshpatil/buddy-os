"""Buddy OS memory for the voice layer.

Gives the voice brain a memory that survives restarts, using the Buddy OS
MemoryArbiter (semantic facts + episodic conversations), saved as JSON under the
Buddy data directory:

- facts the user tells Buddy ("my editor is VS Code") -> semantic memory,
  listed in the voice brain's prompt at every start;
- every spoken exchange -> working memory, archived into an episode every
  ARCHIVE_EVERY turns and at shutdown, so "what did we do yesterday?" can be
  answered with `recall`.

Only turns addressed to Buddy are recorded: speech without the wake phrase never
reaches the voice brain, so it never reaches memory either.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from buddy.memory.arbiter import MemoryArbiter
from buddy.memory.types import MemoryType, SearchQuery

SESSION_ID = "voice"
ARCHIVE_EVERY = 20  # turns
PROFILE_LIMIT = 40  # facts listed in the prompt
CATEGORIES = ("preference", "user_fact", "general")


class VoiceMemory:
    def __init__(self, data_dir: Path, *, save_conversations: bool = True) -> None:
        self.data_dir = data_dir
        self.save_conversations = save_conversations
        self.arbiter = MemoryArbiter(data_dir=data_dir)
        self._turns = 0

    # ---- read ------------------------------------------------------------------

    def profile(self) -> str:
        """What Buddy knows about the user, one fact per line, for the system prompt."""
        facts = self.arbiter.semantic.list_facts(limit=PROFILE_LIMIT)
        return "\n".join(f"- {f.statement}" for f in facts)

    def recall(self, query: str, limit: int = 5) -> list[dict[str, str | float]]:
        results = self.arbiter.search(
            SearchQuery(
                query=query, memory_types=[MemoryType.SEMANTIC, MemoryType.EPISODIC], limit=limit
            )
        )
        return [
            {"kind": r.memory_type.value, "memory": r.content[:600], "score": round(r.score, 2)}
            for r in results
        ]

    # ---- write -----------------------------------------------------------------

    def remember(self, subject: str, relation: str, value: str, category: str = "user_fact") -> str:
        category = category if category in CATEGORIES else "general"
        fact = self.arbiter.remember_fact(
            subject.strip(), relation.strip(), value.strip(), category=category
        )
        self.arbiter.semantic.save_to_disk()
        return fact.statement

    def record(self, role: str, text: str) -> None:
        """Log one spoken turn; archive to an episode every ARCHIVE_EVERY turns."""
        text = " ".join(text.split())
        if not self.save_conversations or not text:
            return
        self.arbiter.record_turn(role, text, SESSION_ID)
        self._turns += 1
        if self._turns >= ARCHIVE_EVERY:
            self.archive()

    def archive(self) -> None:
        """Turn the conversation so far into a searchable episode on disk."""
        turns = self.arbiter.get_working_memory(SESSION_ID).turns
        if not turns:
            return
        first = next((t.content for t in turns if t.role == "user"), turns[0].content)
        summary = f"Voice conversation on {datetime.now():%Y-%m-%d %H:%M}: {first[:120]}"
        self.arbiter.archive_session_to_episode(SESSION_ID, summary=summary, tags=["voice"])
        self.arbiter.episodic.save_to_disk()
        self._turns = 0
