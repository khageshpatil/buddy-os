"""Tests for the Buddy text-to-speech service."""

from __future__ import annotations

import math
import wave

import pytest

from buddy.services.tts import TTSService


def _write_tone_wav(path: str, *, sample_rate: int = 24_000, seconds: float = 0.2) -> None:
    frames = int(sample_rate * seconds)
    with wave.open(path, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        samples = bytearray()
        for index in range(frames):
            # Simple non-zero signal so the test can prove it isn't silence.
            value = int(12000 * math.sin(2 * math.pi * 440 * (index / sample_rate)))
            samples.extend(int(value).to_bytes(2, byteorder="little", signed=True))
        wav_file.writeframes(bytes(samples))


def test_system_fallback_uses_windows_speech(monkeypatch, tmp_path):
    service = TTSService(providers=["system"])

    def fake_run(args, *, check, env, stdout, stderr):
        _ = args, check, stdout, stderr
        _write_tone_wav(env["BUDDY_TTS_PATH"])

        class Result:
            returncode = 0

        return Result()

    monkeypatch.setattr("buddy.services.tts.subprocess.run", fake_run)

    result = service._system_fallback("hello", "wav")

    assert result.provider == "system"
    assert result.format == "wav"
    assert len(result.audio) > 44
    assert result.audio[:4] == b"RIFF"
    assert any(byte != 0 for byte in result.audio[44:])


@pytest.mark.asyncio
async def test_ssml_is_converted_to_text_for_system_provider(monkeypatch):
    service = TTSService(providers=["system"])
    captured: dict[str, str] = {}

    def fake_system(text: str, format: str):
        captured["text"] = text
        return type("Result", (), {"audio": b"wav", "format": format, "provider": "system"})()

    monkeypatch.setattr(service, "_system_fallback", fake_system)
    result = await service.speak("<speak>Hello <break/>Buddy</speak>", ssml=True)

    assert captured["text"] == "Hello Buddy"
    assert result.provider == "system"


@pytest.mark.asyncio
async def test_invalid_ssml_is_rejected():
    with pytest.raises(ValueError, match="SSML input"):
        await TTSService(providers=["system"]).speak("<speak>broken", ssml=True)
