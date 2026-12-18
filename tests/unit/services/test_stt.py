"""Tests for the speech-to-text provider facade."""

from __future__ import annotations

import pytest

from buddy.services.stt import ProviderUnavailableError, STTService, TranscriptResult


@pytest.mark.asyncio
async def test_transcribe_uses_requested_language(monkeypatch):
    service = STTService(providers=["fake"], language="en")
    observed: dict[str, object] = {}

    async def fake_transcribe(provider, audio, sample_rate, channels, language):
        observed.update(
            provider=provider,
            audio=audio,
            sample_rate=sample_rate,
            channels=channels,
            language=language,
        )
        return TranscriptResult(text="bonjour", language=language or "und", provider="fake")

    monkeypatch.setattr(service, "_transcribe_with", fake_transcribe)

    result = await service.transcribe(b"audio", language="fr", sample_rate=8_000, channels=2)

    assert result.text == "bonjour"
    assert observed == {
        "provider": "fake",
        "audio": b"audio",
        "sample_rate": 8_000,
        "channels": 2,
        "language": "fr",
    }


@pytest.mark.asyncio
async def test_transcribe_rejects_empty_audio():
    with pytest.raises(ValueError, match="empty"):
        await STTService(providers=["fake"]).transcribe(b"")


@pytest.mark.asyncio
async def test_transcribe_marks_unavailable_provider_unhealthy(monkeypatch):
    service = STTService(providers=["fake"])

    async def unavailable(*args, **kwargs):
        raise ProviderUnavailableError("not installed")

    monkeypatch.setattr(service, "_transcribe_with", unavailable)

    with pytest.raises(ProviderUnavailableError, match="No STT provider"):
        await service.transcribe(b"audio")
    assert service._healthy["fake"] is False
