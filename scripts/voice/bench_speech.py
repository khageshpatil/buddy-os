"""Measure the local speech pieces on this machine, no microphone or API key needed.

    python scripts/voice/bench_speech.py            # voices + Moonshine STT + wake word
    python scripts/voice/bench_speech.py --whisper  # also time faster-whisper

Kokoro speaks test phrases; those are fed to the wake word detector and to speech
recognition, so every number below is a real measurement on this PC.
"""

from __future__ import annotations

import argparse
import sys
import time

import numpy as np
from loguru import logger
from scipy.signal import resample_poly

logger.remove()
logger.add(sys.stderr, level="WARNING")

from buddy.voice.app import load_config

CFG = load_config()

REPLY = "Sure. I've handed that to Claude Code, and I'll tell you when it's done."
PHRASES = {
    "wake": "Hey Jarvis.",
    "wake+command": "Hey Jarvis, open YouTube.",
    "not wake 1": "Hey Travis, what's up?",
    "not wake 2": "What's the weather like in Mumbai today?",
}
STT_SAMPLES = [
    "Open the BetterDev project and run the tests.",
    "Create a new branch called voice mode and commit my changes.",
    "What time is my meeting tomorrow?",
]


def ms(t0: float) -> str:
    return f"{(time.perf_counter() - t0) * 1000:7.0f} ms"


def to16k(samples: np.ndarray, rate: int) -> np.ndarray:
    pcm = resample_poly(samples, 16000, rate) if rate != 16000 else samples
    return np.clip(pcm * 32767, -32768, 32767).astype(np.int16)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--whisper", action="store_true", help="also time faster-whisper")
    args = ap.parse_args()

    # ---- Kokoro TTS ---------------------------------------------------------------
    from pipecat.services.kokoro.tts import KokoroTTSService

    voice = CFG["speech"]["kokoro_voice"]
    t0 = time.perf_counter()
    kokoro = KokoroTTSService(settings=KokoroTTSService.Settings(voice=voice))._kokoro
    print(f"Kokoro load (first run downloads ~350 MB): {ms(t0)}")

    import asyncio

    async def first_chunk(text: str):
        t = time.perf_counter()
        first = None
        async for samples, rate in kokoro.create_stream(text, voice=voice, lang="en-us"):
            if first is None:
                first = (time.perf_counter() - t) * 1000
        return first, (time.perf_counter() - t) * 1000

    asyncio.run(first_chunk("Warm up."))
    for _ in range(2):
        first, total = asyncio.run(first_chunk(REPLY))
    print(
        f"Kokoro, typical reply: first audio {first:5.0f} ms, whole reply {total:5.0f} ms  ({voice})"
    )

    # Pocket TTS and Piper: time to first audio for the same reply.
    from pipecat.services.pocket_tts.tts import PocketTTSService

    t0 = time.perf_counter()
    pocket = PocketTTSService(
        settings=PocketTTSService.Settings(voice=CFG["speech"]["pocket_voice"])
    )
    print(f"Pocket TTS load: {ms(t0)}")
    for _ in range(2):
        t, first = time.perf_counter(), None
        for _chunk in pocket._model.generate_audio_stream(
            pocket._voice_state, REPLY, copy_state=True
        ):
            if first is None:
                first = (time.perf_counter() - t) * 1000
        total = (time.perf_counter() - t) * 1000
    print(f"Pocket TTS, typical reply: first audio {first:5.0f} ms, whole reply {total:5.0f} ms")

    from pipecat.services.piper.tts import PiperTTSService

    piper = PiperTTSService(
        settings=PiperTTSService.Settings(voice=CFG["speech"]["piper_voice"])
    )._voice
    list(piper.synthesize("Warm up."))
    t = time.perf_counter()
    list(piper.synthesize(REPLY))
    print(f"Piper, typical reply: whole reply {(time.perf_counter() - t) * 1000:5.0f} ms")

    def speak16k(text: str) -> np.ndarray:
        samples, rate = kokoro.create(text, voice=voice, speed=1.0, lang="en-us")
        return to16k(samples, rate)

    # ---- Wake word ----------------------------------------------------------------
    from buddy.voice.gate import OWW_CHUNK, _load_wakeword

    oww = _load_wakeword(CFG["activation"]["wakeword_model"])
    thr = CFG["activation"]["wakeword_threshold"]
    silence = np.zeros(16000, dtype=np.int16)
    print(f"\nWake word '{CFG['activation']['wakeword_model']}' (fires at >= {thr}):")
    for label, text in PHRASES.items():
        audio = np.concatenate([silence, speak16k(text), silence])
        oww.reset()
        scores, t = [], time.perf_counter()
        for i in range(0, len(audio) - OWW_CHUNK + 1, OWW_CHUNK):
            scores.append(max(oww.predict(audio[i : i + OWW_CHUNK]).values()))
        per_chunk = (time.perf_counter() - t) * 1000 / max(1, len(scores))
        top = max(scores)
        verdict = "FIRES" if top >= thr else "quiet"
        print(
            f'  {label:13s} peak {top:.2f} -> {verdict:5s}  ({per_chunk:.1f} ms CPU per 80 ms of audio)  "{text}"'
        )

    # ---- Moonshine STT --------------------------------------------------------------
    from pipecat.services.moonshine.stt import MoonshineSTTService

    t0 = time.perf_counter()
    moon = MoonshineSTTService()._transcriber
    print(f"\nMoonshine load (first run downloads the model): {ms(t0)}")

    def moonshine(pcm: np.ndarray) -> str:
        lines = moon.transcribe_without_streaming(
            (pcm.astype(np.float32) / 32768.0).tolist(), 16000
        ).lines
        return " ".join(line.text for line in lines).strip()

    moonshine(speak16k("Warm up."))
    for text in STT_SAMPLES:
        pcm = speak16k(text)
        t = time.perf_counter()
        out = moonshine(pcm)
        print(f'  Moonshine {ms(t)} for {len(pcm) / 16000:.1f}s of speech -> "{out}"')

    # ---- faster-whisper (optional) --------------------------------------------------
    if args.whisper:
        import ctranslate2
        from faster_whisper import WhisperModel

        gpus = ctranslate2.get_cuda_device_count()
        print(f"\nCUDA devices usable by faster-whisper: {gpus}")
        model_name = CFG["speech"]["whisper_model"]
        t0 = time.perf_counter()
        wm = WhisperModel(model_name, device="cpu", compute_type="int8")
        print(f"Whisper '{model_name}' load (cpu int8): {ms(t0)}")

        def whisper(pcm: np.ndarray) -> str:
            segs, _ = wm.transcribe(pcm.astype(np.float32) / 32768.0, language="en", beam_size=1)
            return " ".join(s.text.strip() for s in segs)

        whisper(speak16k("Warm up."))
        for text in STT_SAMPLES:
            pcm = speak16k(text)
            t = time.perf_counter()
            out = whisper(pcm)
            print(f'  Whisper   {ms(t)} for {len(pcm) / 16000:.1f}s of speech -> "{out}"')


if __name__ == "__main__":
    main()
