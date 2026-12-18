"""
Buddy Cognitive — LLM client abstraction.

Provides a small provider-routing layer over LiteLLM so the cognitive engine
can talk to local Ollama models first and optionally fall back to cloud LLMs.
"""

from __future__ import annotations

import asyncio
import enum
import time
import warnings
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from buddy.config import Settings, get_settings


class ModelTier(str, enum.Enum):
    """Model size / capability tier."""

    FAST = "fast"
    STANDARD = "standard"
    CAPABLE = "capable"


@dataclass(slots=True)
class LLMResponse:
    """Normalized response object returned by LLMClient.complete()."""

    content: str
    model: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    error: str | None = None

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class LLMClient:
    """Minimal async wrapper around LiteLLM with provider fallback."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        system: str | None = None,
        tier: ModelTier = ModelTier.STANDARD,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> LLMResponse:
        prompt_messages = self._compose_messages(messages, system=system)
        providers = self._provider_order(tier)
        last_error: Exception | None = None

        for provider, model, extra_kwargs in providers:
            try:
                start = time.perf_counter()
                response = await self._acompletion(
                    model=model,
                    messages=prompt_messages,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    **extra_kwargs,
                )
                latency_ms = (time.perf_counter() - start) * 1000.0
                content, input_tokens, output_tokens = self._extract_response(response)
                return LLMResponse(
                    content=content,
                    model=model,
                    provider=provider,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    latency_ms=latency_ms,
                )
            except Exception as exc:  # pragma: no cover - provider fallback path
                last_error = exc

        return LLMResponse(
            content="",
            model="",
            provider="",
            error=str(last_error) if last_error else "LLM request failed",
        )

    async def stream(
        self,
        messages: list[dict[str, str]],
        *,
        system: str | None = None,
        tier: ModelTier = ModelTier.FAST,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> AsyncIterator[str]:
        prompt_messages = self._compose_messages(messages, system=system)
        provider, model, extra_kwargs = self._provider_order(tier)[0]
        _ = provider
        stream = await self._acompletion(
            model=model,
            messages=prompt_messages,
            max_tokens=max_tokens,
            temperature=temperature,
            stream=True,
            **extra_kwargs,
        )

        if hasattr(stream, "__aiter__"):
            async for chunk in stream:  # type: ignore[assignment]
                text = self._extract_stream_text(chunk)
                if text:
                    yield text
            return

        for chunk in stream:
            text = self._extract_stream_text(chunk)
            if text:
                yield text

    async def _acompletion(self, **kwargs: Any) -> Any:
        from pydantic.warnings import PydanticDeprecatedSince20

        warnings.filterwarnings("ignore", category=PydanticDeprecatedSince20)
        warnings.filterwarnings(
            "ignore",
            message=r"Valid config keys have changed in V2:.*",
            category=UserWarning,
        )

        import litellm

        completion = getattr(litellm, "acompletion", None)
        if completion is not None:
            return await completion(**kwargs)

        completion = litellm.completion
        return await asyncio.to_thread(completion, **kwargs)

    def _provider_order(self, tier: ModelTier) -> list[tuple[str, str, dict[str, Any]]]:
        settings = self._settings
        ollama_model = f"ollama/{settings.ollama_default_model}"

        if tier == ModelTier.FAST:
            return [
                (
                    "ollama",
                    ollama_model,
                    {"api_base": settings.ollama_base_url},
                ),
                *self._fallback_providers(),
            ]

        if tier == ModelTier.STANDARD:
            return [
                *self._cloud_or_local_defaults(),
                *self._fallback_providers(skip_local=True),
            ]

        return [
            *self._capable_defaults(),
            *self._fallback_providers(skip_local=True),
        ]

    def _cloud_or_local_defaults(self) -> list[tuple[str, str, dict[str, Any]]]:
        settings = self._settings
        if settings.openai_api_key:
            return [("openai", "gpt-4o-mini", {})]
        return [
            (
                "ollama",
                f"ollama/{settings.ollama_default_model}",
                {"api_base": settings.ollama_base_url},
            )
        ]

    def _capable_defaults(self) -> list[tuple[str, str, dict[str, Any]]]:
        settings = self._settings
        if settings.anthropic_api_key:
            return [("anthropic", "claude-3-5-sonnet-latest", {})]
        if settings.openai_api_key:
            return [("openai", "gpt-4o", {})]
        return [
            (
                "ollama",
                f"ollama/{settings.ollama_default_model}",
                {"api_base": settings.ollama_base_url},
            )
        ]

    def _fallback_providers(
        self, *, skip_local: bool = False
    ) -> list[tuple[str, str, dict[str, Any]]]:
        settings = self._settings
        providers: list[tuple[str, str, dict[str, Any]]] = []
        if not skip_local:
            providers.append(
                (
                    "ollama",
                    f"ollama/{settings.ollama_default_model}",
                    {"api_base": settings.ollama_base_url},
                )
            )
        if settings.openai_api_key:
            providers.append(("openai", "gpt-4o-mini", {}))
        if settings.anthropic_api_key:
            providers.append(("anthropic", "claude-3-5-sonnet-latest", {}))
        return providers

    def _compose_messages(
        self,
        messages: list[dict[str, str]],
        *,
        system: str | None = None,
    ) -> list[dict[str, str]]:
        prompt_messages: list[dict[str, str]] = []
        if system:
            prompt_messages.append({"role": "system", "content": system})
        prompt_messages.extend(messages)
        return prompt_messages

    def _extract_response(self, response: Any) -> tuple[str, int, int]:
        choices = getattr(response, "choices", [])
        content = ""
        if choices:
            first_choice = choices[0]
            message = getattr(first_choice, "message", None)
            if message is not None:
                content = getattr(message, "content", "") or ""
            if not content:
                delta = getattr(first_choice, "delta", None)
                if delta is not None:
                    content = getattr(delta, "content", "") or ""

        usage = getattr(response, "usage", None)
        input_tokens = int(getattr(usage, "prompt_tokens", 0) or 0) if usage is not None else 0
        output_tokens = int(getattr(usage, "completion_tokens", 0) or 0) if usage is not None else 0
        return content, input_tokens, output_tokens

    def _extract_stream_text(self, chunk: Any) -> str:
        choices = getattr(chunk, "choices", None)
        if not choices:
            return ""
        first_choice = choices[0]
        delta = getattr(first_choice, "delta", None)
        if delta is not None:
            return getattr(delta, "content", "") or ""
        message = getattr(first_choice, "message", None)
        if message is not None:
            return getattr(message, "content", "") or ""
        return ""
