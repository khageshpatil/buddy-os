"""Mic gate with synthetic speech: wake word, muting while Buddy talks, interruption.

Slow: synthesizes speech with Kokoro and runs openWakeWord (models download once).
"""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("pipecat")
pytest.importorskip("openwakeword")

from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    InputAudioRawFrame,
    InterruptionFrame,
)
from pipecat.tests.utils import run_test
from scipy.signal import resample_poly

from buddy.voice.gate import ConversationState, WakeWordGate

pytestmark = [pytest.mark.unit, pytest.mark.slow]
FRAME = 320  # 20 ms at 16 kHz
ACTIVATION = {
    "mode": "wakeword",
    "wakeword_model": "hey_jarvis",
    "wakeword_threshold": 0.5,
    "followup_seconds": 8,
    "chime": False,
}


@pytest.fixture(scope="module")
def speak():
    from pipecat.services.kokoro.tts import KokoroTTSService

    kokoro = KokoroTTSService(settings=KokoroTTSService.Settings(voice="bm_george"))._kokoro

    def _speak(text: str) -> np.ndarray:
        samples, rate = kokoro.create(text, voice="bm_george", speed=1.0, lang="en-us")
        return np.clip(resample_poly(samples, 16000, rate) * 32767, -32768, 32767).astype(np.int16)

    return _speak


def _frames(pcm, tag, out):
    for i in range(0, len(pcm) - FRAME + 1, FRAME):
        out.append(
            (
                tag,
                InputAudioRawFrame(
                    audio=pcm[i : i + FRAME].tobytes(), sample_rate=16000, num_channels=1
                ),
            )
        )


async def test_wake_word_gate(speak):
    quiet = np.zeros(8000, dtype=np.int16)
    command = speak("Open YouTube and play some music.")
    plan: list = []
    _frames(quiet, "silence", plan)
    _frames(command, "before wake", plan)
    _frames(quiet, "silence", plan)
    _frames(speak("Hey Jarvis."), "wake", plan)
    _frames(np.zeros(4000, dtype=np.int16), "silence", plan)
    _frames(command, "after wake", plan)
    plan.append(("ctl", BotStartedSpeakingFrame()))
    _frames(command, "over bot", plan)
    _frames(speak("Hey Jarvis, stop."), "wake over bot", plan)
    plan.append(("ctl", BotStoppedSpeakingFrame()))

    state = ConversationState()
    down, _ = await run_test(
        WakeWordGate(state, ACTIVATION), frames_to_send=[f for _, f in plan], observers=[state]
    )

    audio = [f for f in down if isinstance(f, InputAudioRawFrame)]
    tags = [t for t, f in plan if isinstance(f, InputAudioRawFrame)]
    live: dict[str, list[bool]] = {}
    for tag, f in zip(tags, audio, strict=True):
        live.setdefault(tag, []).append(np.abs(np.frombuffer(f.audio, dtype=np.int16)).max() > 0)

    assert not any(live["before wake"]), "speech before the wake word must be muted"
    assert sum(live["after wake"]) / len(live["after wake"]) > 0.9, (
        "a command after the wake word must pass"
    )
    assert not any(live["over bot"]), "the mic must be muted while Buddy talks"
    assert any(isinstance(f, InterruptionFrame) for f in down), "the wake word must interrupt Buddy"
