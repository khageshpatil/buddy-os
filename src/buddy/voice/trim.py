"""Cut dead air out of synthesized speech.

Some local voices pad every sentence: Pocket TTS adds ~0.5-0.65 s of silence before
the first word and ~0.2-0.3 s after the last (measured on this PC). That half second
lands straight on top of reply latency, and again between sentences. This processor
sits between the TTS and the speakers and:
  - drops silence before the first audible sound of each utterance,
  - shortens any pause in the middle to at most `max_pause_ms`,
  - keeps at most `tail_ms` of silence when the utterance ends.
It holds back only silent audio, so audible audio is never delayed.
"""

from __future__ import annotations

import numpy as np
from pipecat.frames.frames import (
    Frame,
    InterruptionFrame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor


class SilenceTrimmer(FrameProcessor):
    def __init__(
        self,
        threshold: float = 0.02,
        lead_ms: int = 20,
        max_pause_ms: int = 250,
        tail_ms: int = 80,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self._thr = int(threshold * 32767)
        self._lead_ms, self._max_pause_ms, self._tail_ms = lead_ms, max_pause_ms, tail_ms
        self._reset()

    def _reset(self):
        self._heard = False  # audible audio seen in this utterance yet?
        self._held: list[TTSAudioRawFrame] = []

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if isinstance(frame, (TTSStartedFrame, InterruptionFrame)):
            self._reset()
            await self.push_frame(frame, direction)
        elif isinstance(frame, TTSAudioRawFrame):
            await self._audio(frame, direction)
        elif isinstance(frame, TTSStoppedFrame):
            await self._release(self._tail_ms, direction)
            self._reset()
            await self.push_frame(frame, direction)
        else:
            await self.push_frame(frame, direction)

    async def _audio(self, frame: TTSAudioRawFrame, direction: FrameDirection):
        pcm = np.frombuffer(frame.audio, dtype=np.int16)
        loud = np.flatnonzero(np.abs(pcm) > self._thr)
        if loud.size == 0:
            if self._heard:
                self._held.append(frame)  # a pause, or the tail: decide when we know which
            return  # leading silence: drop
        if not self._heard:
            # First sound of the utterance: trim the silent start of this chunk too.
            keep_from = (
                max(0, loud[0] - frame.sample_rate * self._lead_ms // 1000) * frame.num_channels
            )
            frame.audio = pcm[keep_from:].tobytes()
            frame.num_frames = len(frame.audio) // (2 * frame.num_channels)
            self._heard = True
        else:
            await self._release(self._max_pause_ms, direction)
        await self.push_frame(frame, direction)

    async def _release(self, max_ms: int, direction: FrameDirection):
        """Send held silent frames, but no more than max_ms of them."""
        budget = max_ms
        for f in self._held:
            dur = 1000 * f.num_frames / f.sample_rate
            if dur > budget:
                break
            budget -= dur
            await self.push_frame(f, direction)
        self._held = []
