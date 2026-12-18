"""
Buddy Memory — Context Assembler & Budget Allocator.

Constructs the prompt context window for the cognitive engine within a budget constraint
(e.g., 8K to 128K tokens).

Architecture Reference:
    - Design Document §11.4: "Context Assembly Strategy"
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from buddy.memory.types import Fact, SearchResult, Turn
from buddy.memory.working import WorkingMemory, estimate_tokens


@dataclass
class ContextWindow:
    """Assembled context payload ready for model ingestion."""

    system_prompt: str
    user_preferences: list[Fact]
    working_turns: list[Turn]
    retrieved_memories: list[SearchResult]
    scratchpad: dict[str, Any]
    total_estimated_tokens: int

    def format_as_messages(self) -> list[dict[str, str]]:
        """Format assembled context as a standard OpenAI/Anthropic OpenAI-style message list."""
        messages: list[dict[str, str]] = []

        # System prompt + preferences header
        sys_parts = [self.system_prompt]
        if self.user_preferences:
            sys_parts.append("\nUser Preferences & Facts:")
            for p in self.user_preferences:
                sys_parts.append(f"- {p.statement}")

        if self.retrieved_memories:
            sys_parts.append("\nRelevant Long-Term Memories:")
            for m in self.retrieved_memories:
                m_type = (
                    m.memory_type.value if hasattr(m.memory_type, "value") else str(m.memory_type)
                )
                sys_parts.append(f"- [{m_type}] {m.content}")

        messages.append({"role": "system", "content": "\n".join(sys_parts)})

        # Working conversation turns
        for turn in self.working_turns:
            messages.append({"role": turn.role, "content": turn.content})

        return messages


class ContextAssembler:
    """
    Context Assembler enforcing allocation budgets across context components.
    """

    def __init__(self, max_context_budget_tokens: int = 16000) -> None:
        self.max_budget = max_context_budget_tokens

    def assemble(
        self,
        working_memory: WorkingMemory,
        retrieved_memories: list[SearchResult] | None = None,
        preferences: list[Fact] | None = None,
        override_system_prompt: str | None = None,
    ) -> ContextWindow:
        """
        Assemble system prompt, preferences, retrieved memories, and working turns
        into a bounded ContextWindow.
        """
        retrieved_memories = retrieved_memories or []
        preferences = preferences or []

        sys_prompt = (
            override_system_prompt
            or working_memory.system_prompt
            or "You are Buddy, an advanced open-source personal AI Operating System assistant."
        )

        # Estimate base tokens for system prompt + preferences
        sys_tokens = estimate_tokens(sys_prompt)
        pref_tokens = sum(estimate_tokens(p.statement) for p in preferences)
        mem_tokens = sum(estimate_tokens(m.content) for m in retrieved_memories)

        base_tokens = sys_tokens + pref_tokens + mem_tokens

        # Available budget for turns
        available_turn_budget = max(500, self.max_budget - base_tokens)

        # Filter working turns to fit available budget
        packed_turns: list[Turn] = []
        accumulated_turn_tokens = 0

        for turn in reversed(working_memory.turns):
            turn_tok = turn.tokens if turn.tokens > 0 else estimate_tokens(turn.content)
            if accumulated_turn_tokens + turn_tok <= available_turn_budget:
                packed_turns.insert(0, turn)
                accumulated_turn_tokens += turn_tok
            else:
                break

        total_tokens = base_tokens + accumulated_turn_tokens

        return ContextWindow(
            system_prompt=sys_prompt,
            user_preferences=preferences,
            working_turns=packed_turns,
            retrieved_memories=retrieved_memories,
            scratchpad=dict(working_memory._scratchpad),
            total_estimated_tokens=total_tokens,
        )
