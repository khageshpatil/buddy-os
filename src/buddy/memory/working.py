"""
Buddy Memory — Working Memory Engine.

Working memory is the high-speed, volatile RAM of Buddy OS.
It tracks the active conversation turn buffer, scratchpad variables,
and current session context with strict token limit constraints.

Architecture Reference:
    - Design Document §11.1: "Working Memory (Redis / In-Memory)"
    - Cognitive Architecture §9.1: "When to Read Working Memory"
"""

from __future__ import annotations

from typing import Any

from buddy.config import Settings, get_settings
from buddy.kernel.errors import WorkingMemoryOverflowError
from buddy.logging import get_logger
from buddy.memory.types import Turn

log = get_logger(__name__)


def estimate_tokens(text: str) -> int:
    """Rough rule-of-thumb token estimator (4 chars per token average)."""
    if not text:
        return 0
    return max(1, len(text) // 4)


class WorkingMemory:
    """
    Working Memory container managing active turns and session scratchpad.

    Maintains total token budget compliance. When adding turns that exceed
    the token limit, older non-system turns can be evicted or summarized.
    """

    def __init__(
        self,
        session_id: str = "default_session",
        *,
        max_token_limit: int | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.session_id = session_id
        self._settings = settings or get_settings()
        self.token_limit = (
            max_token_limit
            if max_token_limit is not None
            else self._settings.buddy_working_memory_token_limit
        )

        self._turns: list[Turn] = []
        self._scratchpad: dict[str, Any] = {}
        self._system_prompt: str | None = None
        self._summary: str | None = None

    # ── System Prompt & Summary ───────────────────────────────────────

    @property
    def system_prompt(self) -> str | None:
        return self._system_prompt

    def set_system_prompt(self, prompt: str) -> None:
        self._system_prompt = prompt

    @property
    def summary(self) -> str | None:
        return self._summary

    def set_summary(self, summary: str) -> None:
        self._summary = summary

    # ── Turn Management ───────────────────────────────────────────────

    @property
    def turns(self) -> list[Turn]:
        """Get copy of all active conversation turns."""
        return list(self._turns)

    @property
    def current_token_count(self) -> int:
        """Calculate current total token usage across system prompt, summary, and turns."""
        total = 0
        if self._system_prompt:
            total += estimate_tokens(self._system_prompt)
        if self._summary:
            total += estimate_tokens(self._summary)

        for turn in self._turns:
            tokens = turn.tokens if turn.tokens > 0 else estimate_tokens(turn.content)
            total += tokens

        return total

    def add_turn(
        self,
        role: str,
        content: str,
        *,
        metadata: dict[str, Any] | None = None,
        auto_evict: bool = True,
    ) -> Turn:
        """
        Add a message turn to working memory.

        Args:
            role: "user", "assistant", "system", or "tool"
            content: Text payload of turn
            metadata: Optional metadata dictionary
            auto_evict: If True, automatically evicts oldest user/assistant turns
                        when token limit is exceeded. If False, raises WorkingMemoryOverflowError.

        Returns:
            The created Turn.
        """
        tokens = estimate_tokens(content)
        turn = Turn(
            role=role,
            content=content,
            tokens=tokens,
            metadata=metadata or {},
        )

        self._turns.append(turn)

        # Token enforcement
        if self.current_token_count > self.token_limit:
            if auto_evict:
                self.evict_to_fit_budget()
            else:
                self._turns.pop()  # Rollback
                raise WorkingMemoryOverflowError(
                    f"Working memory token limit ({self.token_limit}) exceeded",
                    details={
                        "token_limit": self.token_limit,
                        "attempted_tokens": self.current_token_count + tokens,
                    },
                )

        log.debug(
            "working_memory.add_turn",
            session_id=self.session_id,
            role=role,
            tokens=tokens,
            total_tokens=self.current_token_count,
        )
        return turn

    def evict_to_fit_budget(self) -> int:
        """
        Evict oldest non-system turns until total token count fits within limit.

        Returns:
            Number of turns evicted.
        """
        evicted_count = 0
        while self.current_token_count > self.token_limit and self._turns:
            # Find first non-system turn to evict
            target_idx = None
            for idx, t in enumerate(self._turns):
                if t.role != "system":
                    target_idx = idx
                    break

            if target_idx is None:
                # Only system turns left, cannot evict system turns automatically
                log.warning("working_memory.only_system_turns_left")
                break

            removed = self._turns.pop(target_idx)
            evicted_count += 1
            log.info(
                "working_memory.turn_evicted",
                role=removed.role,
                turn_id=removed.turn_id,
                tokens=removed.tokens,
            )

        return evicted_count

    def clear_turns(self) -> None:
        """Clear all turns while keeping scratchpad and system prompt."""
        self._turns.clear()
        self._summary = None

    # ── Scratchpad (Key-Value Workspace) ─────────────────────────────

    def get_scratchpad(self, key: str, default: Any = None) -> Any:
        return self._scratchpad.get(key, default)

    def set_scratchpad(self, key: str, value: Any) -> None:
        self._scratchpad[key] = value

    def delete_scratchpad(self, key: str) -> None:
        self._scratchpad.pop(key, None)

    def clear_scratchpad(self) -> None:
        self._scratchpad.clear()

    # ── Snapshot & Serialization ──────────────────────────────────────

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "token_limit": self.token_limit,
            "system_prompt": self._system_prompt,
            "summary": self._summary,
            "turns": [t.to_dict() for t in self._turns],
            "scratchpad": self._scratchpad,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkingMemory:
        wm = cls(
            session_id=data.get("session_id", "default_session"),
            max_token_limit=data.get("token_limit"),
        )
        wm._system_prompt = data.get("system_prompt")
        wm._summary = data.get("summary")
        wm._scratchpad = data.get("scratchpad", {})
        wm._turns = [Turn.from_dict(t) for t in data.get("turns", [])]
        return wm

    def clear_all(self) -> None:
        """Full reset of working memory."""
        self._turns.clear()
        self._scratchpad.clear()
        self._system_prompt = None
        self._summary = None
