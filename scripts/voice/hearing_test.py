"""Which speech recognizer hears YOUR voice best?

    python scripts/voice/hearing_test.py

You read five sentences aloud. Every engine then transcribes the same recordings and
is scored against what you actually said (word error rate: lower is better), with
how long it took. Recordings stay in memory and are never saved.
"""

from __future__ import annotations

import re
import sys
import time

import numpy as np
import sounddevice as sd
from loguru import logger

from buddy.voice import cuda_libs

cuda_libs.add_cuda_dlls()
logger.remove()

RATE = 16000
SENTENCES = [
    "Hey Buddy, open YouTube.",
    "In BetterDev, run the tests and tell me which ones fail.",
    "Create a new branch called voice mode and commit my changes.",
    "What's the weather like in Mumbai today?",
    "Check the Agent Guard repo for errors and fix them.",
]
HOTWORDS = "Buddy BetterDev Agent Guard Claude Code"
ALIASES = {
    "better dev": "betterdev",
    "agent guard": "agentguard",
    "you tube": "youtube",
    "what is": "whats",
}


def record(prompt: str) -> np.ndarray:
    print(f'\n  Say:  "{prompt}"')
    input("  Press Enter, then speak. Press Enter again when you're done.")
    chunks: list[np.ndarray] = []
    with sd.InputStream(
        samplerate=RATE, channels=1, dtype="float32", callback=lambda d, *_: chunks.append(d.copy())
    ):
        input("  ● recording… (Enter to stop)")
    audio = np.concatenate(chunks)[:, 0] if chunks else np.zeros(RATE, dtype=np.float32)
    print(f"  got {len(audio) / RATE:.1f} s")
    return audio


def norm(text: str) -> list[str]:
    t = re.sub(r"[^a-z0-9' ]", " ", text.lower()).replace("'", "")
    t = " ".join(t.split())
    for a, b in ALIASES.items():
        t = t.replace(a, b)
    return t.split()


def wer(ref: str, hyp: str) -> float:
    r, h = norm(ref), norm(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev = cur
    return d[len(h)] / max(1, len(r))


def engines():
    """(name, transcribe(audio) -> text) for every engine that loads on this PC."""
    from pipecat.services.moonshine.stt import MoonshineSTTService

    from buddy.voice import speech
    from buddy.voice.app import load_config

    moon = MoonshineSTTService()._transcriber
    moon.set_keyterms(speech.keyterms(load_config()))

    def moonshine(a):
        s = moon.create_stream()
        s.start()
        s.add_audio(a.tolist(), RATE)
        out = " ".join(line.text for line in s.stop().lines)
        s.close()
        return out

    yield "Moonshine small (CPU, now)", moonshine

    from faster_whisper import WhisperModel

    for name, ct in [
        ("small.en", "float16"),
        ("distil-medium.en", "float16"),
        ("turbo", "float16"),
    ]:
        try:
            model = WhisperModel(name, device="cuda", compute_type=ct)
        except Exception as e:
            print(f"  (skipping Whisper {name}: {e})")
            continue

        def whisper(a, m=model):
            segs, _ = m.transcribe(a, language="en", beam_size=1, hotwords=HOTWORDS)
            return " ".join(s.text.strip() for s in segs)

        whisper(np.zeros(RATE, dtype=np.float32))  # warm up the GPU
        yield f"Whisper {name} (GPU)", whisper


def main():
    print("Hearing test: read each sentence in your normal voice, as you'd talk to Buddy.")
    print("Close Buddy first so it doesn't answer you.")
    clips = [record(s) for s in SENTENCES]
    print("\nTranscribing with each engine (first run of a Whisper model downloads it)…")
    results = []
    for name, fn in engines():
        errs, times, outs = [], [], []
        for ref, audio in zip(SENTENCES, clips):
            t = time.perf_counter()
            out = fn(audio)
            times.append(time.perf_counter() - t)
            errs.append(wer(ref, out))
            outs.append(out)
        results.append((name, float(np.mean(errs)), float(np.mean(times)), outs))
        print(
            f"\n{name}: {np.mean(errs) * 100:.0f}% words wrong, {np.mean(times) * 1000:.0f} ms per sentence"
        )
        for ref, out, e in zip(SENTENCES, outs, errs):
            print(f"   {'ok ' if e == 0 else f'{e * 100:3.0f}%'}  {out.strip()!r}")
    print("\nSummary (best first):")
    for name, e, t, _ in sorted(results, key=lambda r: (r[1], r[2])):
        print(f"  {e * 100:4.0f}% words wrong   {t * 1000:5.0f} ms   {name}")
    input("\nDone. Press Enter to close.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
