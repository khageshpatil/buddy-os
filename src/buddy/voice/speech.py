"""Builds the speech-to-text and text-to-speech services named in config.toml.

Local engines need no account; cloud engines are faster but need an API key.
Imports happen inside each branch so you only need the packages you use.
"""

from __future__ import annotations

import os


def _key(name: str) -> str:
    value = os.getenv(name, "")
    if not value:
        raise SystemExit(
            f"{name} is not set. Add it to jarvis/.env or switch to a local engine in config.toml."
        )
    return value


def keyterms(cfg: dict) -> list[str]:
    """Words speech recognition should favour: the assistant's name, Claude Code, your project folders."""
    import re
    from pathlib import Path

    terms = [cfg.get("assistant_name", "Buddy"), "Claude Code", *cfg["speech"].get("keyterms", [])]
    root = Path(os.path.expanduser(cfg["worker"]["default_project_dir"]))
    if root.is_dir():
        for d in sorted(root.iterdir()):
            name = re.sub(r"[_\-]+", " ", d.name).strip()  # "Buddy_OS" -> "Buddy OS"
            if d.is_dir() and not d.name.startswith(".") and len(name.split()) <= 3:
                terms.append(name)
    return list(dict.fromkeys(t for t in terms if t))[:60]


def make_stt(cfg: dict):
    """cfg is the whole config (speech settings plus names used to bias recognition)."""
    speech = cfg["speech"]
    kind = speech["stt"]
    if kind == "moonshine":
        # Local, CPU, ONNX, transcribing while you talk: ~300 ms after you stop (batch: ~670 ms).
        from buddy.voice.stt_stream import StreamingMoonshineSTTService

        return StreamingMoonshineSTTService(keyterms=keyterms(cfg))
    if kind == "moonshine-batch":
        # Pipecat's own Moonshine service: transcribes the whole utterance after you stop.
        from pipecat.services.moonshine.stt import MoonshineSTTService

        return MoonshineSTTService()
    if kind == "whisper":
        # Local faster-whisper. On CPU int8 is the fast path; on an NVIDIA GPU use float16.
        from pipecat.services.whisper.stt import WhisperSTTService

        device = speech.get("whisper_device", "cpu")
        return WhisperSTTService(
            device=device,
            compute_type="int8" if device == "cpu" else "float16",
            settings=WhisperSTTService.Settings(
                model=speech.get("whisper_model", "distil-small.en")
            ),
        )
    if kind == "deepgram":
        # Cloud, streams while you talk, and decides the end of your turn itself (Flux).
        from pipecat.services.deepgram.flux.stt import DeepgramFluxSTTService

        return DeepgramFluxSTTService(api_key=_key("DEEPGRAM_API_KEY"))
    raise SystemExit(f"Unknown stt engine '{kind}' in config.toml")


def make_tts(cfg: dict):
    kind = cfg["tts"]
    if kind == "pocket":
        # Local Kyutai Pocket TTS: streams on CPU, ~150-250 ms to first audio on a Ryzen 5 5600H.
        from pipecat.services.pocket_tts.tts import PocketTTSService

        return PocketTTSService(
            settings=PocketTTSService.Settings(voice=cfg.get("pocket_voice", "george"))
        )
    if kind == "piper":
        # Local Piper: fastest on CPU (~70-250 ms per sentence), more robotic.
        from pipecat.services.piper.tts import PiperTTSService

        return PiperTTSService(
            settings=PiperTTSService.Settings(voice=cfg.get("piper_voice", "en_GB-alan-medium"))
        )
    if kind == "kokoro":
        # Local, natural, but ~0.6-2.5 s per sentence on this CPU; fast only on a GPU.
        from pipecat.services.kokoro.tts import KokoroTTSService

        return KokoroTTSService(
            settings=KokoroTTSService.Settings(voice=cfg.get("kokoro_voice", "bm_george"))
        )
    if kind == "cartesia":
        # Cloud, websocket streaming, ~100 ms to first audio.
        from pipecat.services.cartesia.tts import CartesiaTTSService

        voice = cfg.get("cartesia_voice_id") or None
        kwargs = {"settings": CartesiaTTSService.Settings(voice=voice)} if voice else {}
        return CartesiaTTSService(api_key=_key("CARTESIA_API_KEY"), **kwargs)
    raise SystemExit(f"Unknown tts engine '{kind}' in config.toml")


def stt_decides_turns(cfg: dict) -> bool:
    """Deepgram Flux ends turns itself, so local turn detection steps aside."""
    return cfg["stt"] == "deepgram"
