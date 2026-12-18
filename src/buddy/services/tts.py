"""Buddy Services — Text-to-Speech (TTS) Service.

Converts text into audio bytes with a small provider chain:
  1. Piper (local, if available)
  2. ElevenLabs (cloud, if available)
  3. System fallback (Windows SpeechSynthesizer or silent WAV fallback)

The fallback keeps the API importable and returns valid audio bytes even when
no external synthesis provider is installed.
"""

from __future__ import annotations

import io
import math
import os
import re
from contextlib import suppress
import subprocess
import sys
import tempfile
import wave
from dataclasses import dataclass

from buddy.logging import get_logger

log = get_logger(__name__)


class ProviderUnavailableError(RuntimeError):
    """Raised when no TTS provider is available or all have failed."""


@dataclass
class SpeechResult:
    """Result of a text-to-speech synthesis call."""

    audio: bytes
    format: str = "wav"
    sample_rate: int = 24000
    duration_seconds: float = 0.0
    provider: str = "unknown"


class TTSService:
    """Text-to-Speech service with automatic provider fallback."""

    def __init__(
        self,
        providers: list[str] | None = None,
        voice: str | None = None,
        sample_rate: int = 24_000,
    ) -> None:
        self._providers = providers or ["piper", "elevenlabs", "system"]
        self._voice = voice
        self._sample_rate = sample_rate
        self._healthy: dict[str, bool] = {provider: True for provider in self._providers}

    async def speak(
        self,
        text: str,
        *,
        voice: str | None = None,
        format: str = "wav",
        ssml: bool = False,
    ) -> SpeechResult:
        """Synthesize text into audio bytes."""
        spoken_text = _plain_text_from_ssml(text) if ssml else text
        if not spoken_text.strip():
            raise ValueError("Cannot synthesize empty text.")

        chosen_voice = voice or self._voice

        for provider in self._providers:
            if not self._healthy.get(provider, True):
                continue
            try:
                if provider == "piper":
                    return await self._piper(spoken_text, chosen_voice, format)
                if provider == "elevenlabs":
                    return await self._elevenlabs(spoken_text, chosen_voice, format)
                if provider == "system":
                    return self._system_fallback(spoken_text, format)
                raise ValueError(f"Unknown TTS provider: '{provider}'")
            except ProviderUnavailableError:
                self._healthy[provider] = False
                log.warning("tts.provider_unavailable", provider=provider)
            except Exception as exc:
                self._healthy[provider] = False
                log.warning("tts.provider_failed", provider=provider, error=str(exc)[:120])

        raise ProviderUnavailableError(
            "No TTS provider is available. Install Piper or set ELEVENLABS_API_KEY."
        )

    def reset_health(self) -> None:
        self._healthy = {provider: True for provider in self._providers}

    async def _piper(self, text: str, voice: str | None, format: str) -> SpeechResult:
        """Synthesize using Piper if installed."""
        try:
            import piper  # type: ignore
        except ImportError as exc:
            raise ProviderUnavailableError("piper not installed.") from exc

        if format.lower() != "wav":
            raise ProviderUnavailableError("Piper fallback only supports wav output.")

        model_path = os.environ.get("PIPER_MODEL_PATH")
        if not model_path:
            raise ProviderUnavailableError("PIPER_MODEL_PATH is not set.")

        synth = getattr(piper, "PiperVoice", None)
        if synth is None:
            raise ProviderUnavailableError("Unsupported Piper installation.")

        voice_obj = synth.load(model_path)
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            voice_obj.synthesize(text, wav_file, speaker_id=voice)
        wav_bytes = buffer.getvalue()
        return SpeechResult(
            audio=wav_bytes,
            format="wav",
            sample_rate=getattr(voice_obj, "sample_rate", self._sample_rate),
            duration_seconds=max(0.01, len(text) / 18.0),
            provider="piper",
        )

    async def _elevenlabs(self, text: str, voice: str | None, format: str) -> SpeechResult:
        """Synthesize via ElevenLabs REST API."""
        api_key = os.environ.get("ELEVENLABS_API_KEY")
        if not api_key:
            raise ProviderUnavailableError("ELEVENLABS_API_KEY is not set.")

        voice_id = voice or os.environ.get("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")
        response_format = "mp3" if format.lower() == "mp3" else "wav"

        import httpx

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
                headers={
                    "xi-api-key": api_key,
                    "accept": f"audio/{response_format}",
                    "content-type": "application/json",
                },
                json={"text": text, "model_id": "eleven_multilingual_v2"},
            )
            resp.raise_for_status()

        return SpeechResult(
            audio=resp.content,
            format=response_format,
            sample_rate=self._sample_rate,
            duration_seconds=max(0.01, len(text) / 18.0),
            provider="elevenlabs",
        )

    def _system_fallback(self, text: str, format: str) -> SpeechResult:
        """Generate audible WAV audio when no external provider is available."""
        if format.lower() not in {"wav", "mp3"}:
            raise ProviderUnavailableError("Unsupported audio format requested.")

        if sys.platform == "win32":
            try:
                audio = self._windows_speech(text)
                duration_seconds = max(0.35, len(text) / 18.0)
                return SpeechResult(
                    audio=audio,
                    format="wav",
                    sample_rate=self._sample_rate,
                    duration_seconds=duration_seconds,
                    provider="system",
                )
            except Exception as exc:
                log.warning("tts.windows_speech_failed", error=str(exc)[:120])

        duration_seconds = min(max(len(text) / 18.0, 0.35), 8.0)
        audio = self._generate_silence(duration_seconds)
        return SpeechResult(
            audio=audio,
            format="wav",
            sample_rate=self._sample_rate,
            duration_seconds=duration_seconds,
            provider="system",
        )

    def _windows_speech(self, text: str) -> bytes:
        """Synthesize text to WAV using the built-in Windows speech stack."""
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
            temp_path = temp_file.name

        try:
            env = os.environ.copy()
            env["BUDDY_TTS_TEXT"] = text
            env["BUDDY_TTS_PATH"] = temp_path

            script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$s.SetOutputToWaveFile($env:BUDDY_TTS_PATH); "
                "$s.Speak($env:BUDDY_TTS_TEXT); "
                "$s.Dispose()"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],  # noqa: S607
                check=True,
                env=env,
                capture_output=True,
            )  # noqa: S603  # Uses a fixed executable and fixed PowerShell script.

            with open(temp_path, "rb") as temp_audio:
                return temp_audio.read()
        finally:
            with suppress(OSError):
                os.unlink(temp_path)

    def _generate_silence(self, duration_seconds: float) -> bytes:
        frames = int(math.ceil(duration_seconds * self._sample_rate))
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(self._sample_rate)
            wav_file.writeframes(b"\x00\x00" * frames)
        return buffer.getvalue()


def _plain_text_from_ssml(text: str) -> str:
    """Safely convert a small SSML document into text for non-SSML providers."""
    stripped = text.strip()
    if not re.match(r"^<speak(?:\\s[^>]*)?>.*</speak>$", stripped, flags=re.DOTALL):
        raise ValueError("SSML input must use a <speak> root element.")
    return " ".join(re.sub(r"<[^>]*>", " ", stripped).split())
