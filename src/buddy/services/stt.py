"""
Buddy Services — Speech-to-Text (STT) Service.

Converts audio bytes or a file path into a text transcript.

Provider chain:
  1. Whisper (local, via faster-whisper or openai-whisper)
  2. OpenAI Whisper API (cloud, requires OPENAI_API_KEY)
  3. Deepgram (streaming-capable, requires DEEPGRAM_API_KEY)

All providers share a common interface::

    svc = STTService()
    transcript = await svc.transcribe(audio_bytes, sample_rate=16000)

Dependencies (optional, install what you need):
    pip install faster-whisper          # local Whisper
    pip install openai                  # OpenAI Whisper API
    pip install deepgram-sdk            # Deepgram

If none are installed, the service raises ProviderUnavailableError with a
helpful message instead of crashing at import time.
"""

from __future__ import annotations

import asyncio
import io
import os
from pathlib import Path
from dataclasses import dataclass, field

from buddy.logging import get_logger

log = get_logger(__name__)


class ProviderUnavailableError(RuntimeError):
    """Raised when no STT provider is available or all have failed."""


@dataclass
class TranscriptResult:
    """Result of a speech-to-text transcription."""

    text: str
    language: str = "en"
    confidence: float = 1.0
    duration_seconds: float = 0.0
    provider: str = "unknown"
    segments: list[dict] = field(default_factory=list)  # Word-level timing


class STTService:
    """
    Speech-to-Text service with automatic provider fallback.

    Args:
        providers:   Ordered list of providers to try.
                     Default: ["whisper_local", "openai_whisper", "deepgram"]
        language:    Target language hint (BCP-47, e.g. "en"). None = auto-detect.
        model_size:  Whisper model size: "tiny", "base", "small", "medium", "large".
    """

    def __init__(
        self,
        providers: list[str] | None = None,
        language: str | None = "en",
        model_size: str = "base",
    ) -> None:
        self._providers = providers or ["whisper_local", "openai_whisper", "deepgram"]
        self._language = language
        self._model_size = model_size
        self._healthy: dict[str, bool] = {p: True for p in self._providers}
        self._whisper_model = None  # Lazy-loaded

    # ── Public API ────────────────────────────────────────────────────

    async def transcribe(
        self,
        audio: bytes,
        *,
        sample_rate: int = 16000,
        channels: int = 1,
        format: str = "wav",
        language: str | None = None,
    ) -> TranscriptResult:
        """
        Transcribe raw audio bytes to text.

        Args:
            audio:       Raw audio bytes (WAV, MP3, OGG, FLAC, etc.)
            sample_rate: Audio sample rate in Hz (default: 16000).
            channels:    Number of audio channels (default: 1 = mono).
            format:      Audio format hint ("wav", "mp3", "ogg", "flac").

        Returns:
            TranscriptResult with .text and metadata.

        Raises:
            ProviderUnavailableError: If all providers fail.
        """
        if not audio:
            raise ValueError("Cannot transcribe empty audio bytes.")

        requested_language = language if language is not None else self._language

        for provider in self._providers:
            if not self._healthy.get(provider, True):
                continue
            try:
                result = await self._transcribe_with(
                    provider, audio, sample_rate, channels, requested_language
                )
                log.info("stt.transcribed", provider=provider, text_len=len(result.text))
                return result
            except ProviderUnavailableError:
                self._healthy[provider] = False
                log.warning("stt.provider_unavailable", provider=provider)
            except Exception as exc:
                self._healthy[provider] = False
                log.warning("stt.provider_failed", provider=provider, error=str(exc)[:120])

        raise ProviderUnavailableError(
            "No STT provider is available. Install faster-whisper, openai, or deepgram-sdk. "
            "See buddy/services/stt.py for setup instructions."
        )

    async def transcribe_file(self, path: str, *, language: str | None = None) -> TranscriptResult:
        """Transcribe an audio file from disk."""
        audio = await asyncio.to_thread(Path(path).read_bytes)
        return await self.transcribe(audio, language=language)

    def reset_health(self) -> None:
        self._healthy = {p: True for p in self._providers}

    # ── Provider implementations ──────────────────────────────────────

    async def _transcribe_with(
        self,
        provider: str,
        audio: bytes,
        sample_rate: int,
        channels: int,
        language: str | None,
    ) -> TranscriptResult:
        if provider == "whisper_local":
            return await self._whisper_local(audio, sample_rate, language)
        if provider == "openai_whisper":
            return await self._openai_whisper(audio, language)
        if provider == "deepgram":
            return await self._deepgram(audio, sample_rate, language)
        raise ValueError(f"Unknown STT provider: '{provider}'")

    async def _whisper_local(
        self, audio: bytes, sample_rate: int, language: str | None
    ) -> TranscriptResult:
        """Transcribe using faster-whisper (local, no API key needed)."""
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except ImportError as exc:
            raise ProviderUnavailableError(
                "faster-whisper not installed. Run: pip install faster-whisper"
            ) from exc

        if self._whisper_model is None:
            log.info("stt.loading_whisper_model", size=self._model_size)
            self._whisper_model = WhisperModel(
                self._model_size,
                device="cpu",
                compute_type="int8",
            )

        # Convert bytes to numpy via soundfile (optional dep)
        try:
            import soundfile as sf  # type: ignore

            buf = io.BytesIO(audio)
            waveform, sr = sf.read(buf, dtype="float32", always_2d=False)
        except ImportError as exc:
            raise ProviderUnavailableError(
                "soundfile not installed. Run: pip install soundfile"
            ) from exc

        segments, info = self._whisper_model.transcribe(
            waveform,
            language=language,
            beam_size=5,
        )
        seg_list = list(segments)
        text = " ".join(s.text.strip() for s in seg_list)
        return TranscriptResult(
            text=text,
            language=info.language,
            confidence=1.0,
            duration_seconds=info.duration,
            provider="whisper_local",
            segments=[{"start": s.start, "end": s.end, "text": s.text} for s in seg_list],
        )

    async def _openai_whisper(self, audio: bytes, language: str | None) -> TranscriptResult:
        """Transcribe via OpenAI Whisper API."""
        import httpx

        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ProviderUnavailableError("OPENAI_API_KEY is not set.")

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                files={"file": ("audio.wav", audio, "audio/wav")},
                data={"model": "whisper-1", "language": language or "en"},
            )
            resp.raise_for_status()
            data = resp.json()

        return TranscriptResult(
            text=data.get("text", ""),
            language=language or "en",
            provider="openai_whisper",
        )

    async def _deepgram(
        self, audio: bytes, sample_rate: int, language: str | None
    ) -> TranscriptResult:
        """Transcribe via Deepgram REST API."""
        api_key = os.environ.get("DEEPGRAM_API_KEY")
        if not api_key:
            raise ProviderUnavailableError("DEEPGRAM_API_KEY is not set.")

        import httpx

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                "https://api.deepgram.com/v1/listen",
                headers={
                    "Authorization": f"Token {api_key}",
                    "Content-Type": "audio/wav",
                },
                params={
                    "model": "nova-2",
                    "language": language or "en",
                    "smart_format": "true",
                },
                content=audio,
            )
            resp.raise_for_status()
            data = resp.json()

        channels = data["results"]["channels"]
        alt = channels[0]["alternatives"][0]
        return TranscriptResult(
            text=alt.get("transcript", ""),
            language=language or "en",
            confidence=alt.get("confidence", 1.0),
            provider="deepgram",
            segments=[
                {"start": w["start"], "end": w["end"], "text": w["word"]}
                for w in alt.get("words", [])
            ],
        )
