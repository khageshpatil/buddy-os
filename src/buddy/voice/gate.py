"""Who is talking, and is Jarvis listening?

`ConversationState` watches every frame in the pipeline (as an observer) and keeps
three flags: the user is speaking, the bot is speaking, the LLM is answering.

`WakeWordGate` sits right after the microphone. Its modes (config.toml [activation]):

  wakephrase  The mic is live; speech is transcribed and Pipecat's wake-phrase turn
              strategy only lets a turn through once it hears "Hey Buddy" (set up
              in main.py). Works for any name, no model training.
  wakeword    An audio wake-word model (openWakeWord, e.g. "hey_jarvis") listens;
              until it fires, silence is passed on, so nothing else runs. Only the
              phrases openWakeWord ships models for are available.
  always      Everything you say is a command.

In the first two modes the mic is replaced by silence while the assistant talks, so
it never hears and interrupts itself through your speakers.
"""

from __future__ import annotations

import io
import math
import os
import struct
import tempfile
import time
import wave

import numpy as np
from loguru import logger
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    Frame,
    InputAudioRawFrame,
    InterruptionFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.observers.base_observer import BaseObserver, FramePushed
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

OWW_RATE = 16000
OWW_CHUNK = 1280  # openWakeWord wants 80 ms chunks at 16 kHz


class ConversationState(BaseObserver):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.user_speaking = False
        self.bot_speaking = False
        self.llm_busy = False
        self.llm_said_text = False  # did the current LLM response produce any words yet?
        self.last_activity = time.monotonic()

    def idle(self) -> bool:
        return not (self.user_speaking or self.bot_speaking or self.llm_busy)

    async def on_push_frame(self, data: FramePushed):
        f = data.frame
        if isinstance(f, UserStartedSpeakingFrame):
            self.user_speaking = True
        elif isinstance(f, UserStoppedSpeakingFrame):
            self.user_speaking = False
        elif isinstance(f, BotStartedSpeakingFrame):
            self.bot_speaking = True
        elif isinstance(f, BotStoppedSpeakingFrame):
            self.bot_speaking = False
        elif isinstance(f, LLMFullResponseStartFrame):
            self.llm_busy, self.llm_said_text = True, False
        elif isinstance(f, (LLMFullResponseEndFrame, InterruptionFrame)):
            self.llm_busy = False  # an interrupted reply never sends its end frame
        elif isinstance(f, LLMTextFrame) and f.text.strip():
            self.llm_said_text = True
        else:
            return
        self.last_activity = time.monotonic()


class WakeWordGate(FrameProcessor):
    def __init__(self, state: ConversationState, cfg: dict, **kwargs):
        super().__init__(**kwargs)
        self._state = state
        self._mode = cfg["mode"]
        self._threshold = float(cfg["wakeword_threshold"])
        self._followup = float(cfg["followup_seconds"])
        self._chime = _make_chime() if cfg.get("chime", True) else None
        self._awake_until = 0.0
        self._buf = np.zeros(0, dtype=np.int16)
        self._oww = _load_wakeword(cfg["wakeword_model"]) if self._mode == "wakeword" else None

    def chime(self):
        if self._chime:
            _play(self._chime)

    # Called by the announcer so the user can answer a spoken update without the wake word.
    def open_for_followup(self, seconds: float | None = None):
        self._awake_until = max(self._awake_until, time.monotonic() + (seconds or self._followup))

    @property
    def awake(self) -> bool:
        s = self._state
        return s.user_speaking or s.llm_busy or time.monotonic() < self._awake_until

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)

        # The output transport and the user aggregator send these upstream, so they reach
        # this gate in order with the mic audio. Observers run asynchronously and can lag,
        # so the gate updates the shared flags itself.
        if isinstance(frame, BotStartedSpeakingFrame):
            self._state.bot_speaking = True
        elif isinstance(frame, BotStoppedSpeakingFrame):
            self._state.bot_speaking = False
            self.open_for_followup()  # reply finished: listen for a follow-up
        elif isinstance(frame, UserStartedSpeakingFrame):
            self._state.user_speaking = True
        elif isinstance(frame, UserStoppedSpeakingFrame):
            self._state.user_speaking = False
            self.open_for_followup()

        if not isinstance(frame, InputAudioRawFrame) or self._mode == "always":
            await self.push_frame(frame, direction)
            return

        if self._mode == "wakeword":
            if self._detect(frame):
                logger.info("Wake word heard")
                self.chime()
                if self._state.bot_speaking or self._state.llm_busy:
                    await self.broadcast_interruption()  # the wake word cuts the assistant off
                self.open_for_followup()
            # Mic is live only while awake and the assistant isn't talking (no self-hearing via speakers).
            live = self.awake and not self._state.bot_speaking
        else:
            # "wakephrase": speech is transcribed and the turn strategy waits for "Hey Buddy"
            # in the text. Only mute while the assistant talks, so it can't hear itself.
            live = not self._state.bot_speaking
        if not live:
            frame = InputAudioRawFrame(
                audio=b"\x00" * len(frame.audio),
                sample_rate=frame.sample_rate,
                num_channels=frame.num_channels,
            )
        await self.push_frame(frame, direction)

    def _detect(self, frame: InputAudioRawFrame) -> bool:
        if frame.sample_rate != OWW_RATE or frame.num_channels != 1:
            return False  # transport is configured for 16 kHz mono; see main.py
        self._buf = np.concatenate([self._buf, np.frombuffer(frame.audio, dtype=np.int16)])
        hit = False
        while len(self._buf) >= OWW_CHUNK:
            chunk, self._buf = self._buf[:OWW_CHUNK], self._buf[OWW_CHUNK:]
            scores = self._oww.predict(chunk)
            if max(scores.values(), default=0.0) >= self._threshold:
                hit = True
        if hit:
            self._oww.reset()  # avoid firing twice on one utterance
        return hit


def _load_wakeword(name: str):
    import openwakeword
    from openwakeword.model import Model

    try:
        return Model(wakeword_models=[name], inference_framework="onnx")
    except Exception:
        # First run: fetch the wake word + shared feature models (~10 MB), then retry.
        logger.info(f"Downloading wake word model '{name}'...")
        file_stem = name
        if name in openwakeword.MODELS:  # "hey_jarvis" -> "hey_jarvis_v0.1"
            file_stem = os.path.basename(openwakeword.MODELS[name]["model_path"]).rsplit(".", 1)[0]
        openwakeword.utils.download_models(model_names=[file_stem])
        return Model(wakeword_models=[name], inference_framework="onnx")


def _make_chime() -> str:
    """Write a 120 ms two-note chime to a temp .wav and return its path."""
    rate, out = 22050, io.BytesIO()
    samples = []
    for freq, dur in ((880, 0.06), (1320, 0.06)):
        n = int(rate * dur)
        for i in range(n):
            env = min(1.0, i / 200, (n - i) / 400)
            samples.append(int(9000 * env * math.sin(2 * math.pi * freq * i / rate)))
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    path = os.path.join(tempfile.gettempdir(), "jarvis_chime.wav")
    with open(path, "wb") as f:
        f.write(out.getvalue())
    return path


def _play(path: str):
    try:
        import winsound

        winsound.PlaySound(
            path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT
        )
    except Exception as e:  # chime is a nicety; never block the audio path on it
        logger.debug(f"Chime failed: {e}")
