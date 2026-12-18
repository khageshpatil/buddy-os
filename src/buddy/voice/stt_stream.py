"""Moonshine speech-to-text that transcribes while you talk.

Pipecat's Moonshine service waits until you stop, then transcribes the whole
utterance (~470 ms on this PC for a sentence). This one feeds a Moonshine stream
as you speak; the stream re-transcribes every 0.5 s on its own, so when you stop
only the last fraction is left (~180 ms measured, same model, same accuracy).

Everything else (when speech starts and stops, metrics, how the transcript is
pushed) is Pipecat's own: only the transcription step itself is swapped.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import AsyncGenerator
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from loguru import logger
from pipecat.frames.frames import Frame, InputAudioRawFrame, TranscriptionFrame
from pipecat.processors.frame_processor import FrameDirection
from pipecat.services.moonshine.stt import (
    MOONSHINE_SAMPLE_RATE,
    MoonshineSTTService,
    moonshine_language_to_frame_language,
)
from pipecat.utils.time import time_now_iso8601
from pipecat.utils.types import assert_given

PRE_ROLL_SECS = 0.5  # speech is detected ~0.2 s after it starts; keep what came before


class StreamingMoonshineSTTService(MoonshineSTTService):
    def __init__(self, keyterms: list[str] | None = None, **kwargs):
        super().__init__(**kwargs)
        if keyterms:
            # Bias recognition toward names it would otherwise mangle ("BetterDev", not "Betadev").
            try:
                self._transcriber.set_keyterms([t.replace(",", " ") for t in keyterms])
            except Exception as e:
                logger.warning(f"Could not set Moonshine key terms: {e}")
        self._pool = ThreadPoolExecutor(
            max_workers=1
        )  # one thread makes every stream call, in order
        self._pre_roll: deque[list[float]] = deque()
        self._pre_roll_len = 0
        self._live = None  # stream being fed right now
        self._pending: deque = deque()  # one stream per speech segment, finished in order

    def _submit(self, fn, *args):
        return asyncio.get_running_loop().run_in_executor(self._pool, fn, *args)

    async def process_audio_frame(self, frame: InputAudioRawFrame, direction: FrameDirection):
        await super().process_audio_frame(frame, direction)
        if self._muted or frame.sample_rate != MOONSHINE_SAMPLE_RATE:
            return
        samples = (np.frombuffer(frame.audio, dtype=np.int16).astype(np.float32) / 32768.0).tolist()
        if self._live is not None:
            self._submit(self._live.add_audio, samples, MOONSHINE_SAMPLE_RATE)
            return
        self._pre_roll.append(samples)
        self._pre_roll_len += len(samples)
        while (
            self._pre_roll_len > PRE_ROLL_SECS * MOONSHINE_SAMPLE_RATE and len(self._pre_roll) > 1
        ):
            self._pre_roll_len -= len(self._pre_roll.popleft())

    async def _handle_user_started_speaking(self, frame):
        await super()._handle_user_started_speaking(frame)
        stream = self._transcriber.create_stream()
        pre = [s for chunk in self._pre_roll for s in chunk]
        self._pre_roll.clear()
        self._pre_roll_len = 0

        def begin():
            stream.start()
            if pre:
                stream.add_audio(pre, MOONSHINE_SAMPLE_RATE)

        self._submit(begin)
        self._live = stream
        self._pending.append(stream)

    async def _handle_user_stopped_speaking(self, frame):
        self._live = None
        before = self._segment_count
        await super()._handle_user_stopped_speaking(frame)
        if self._segment_count < before and self._pending:
            # Pipecat dropped this segment (e.g. it was spoken while muted): drop its stream too.
            self._submit(_finish, self._pending.pop())

    async def run_stt(self, audio: bytes) -> AsyncGenerator[Frame | None, None]:
        if not self._pending:  # nothing streamed for this segment: transcribe it the batch way
            async for f in super().run_stt(audio):
                yield f
            return
        await self.start_processing_metrics()
        try:
            text = await self._submit(_finish, self._pending.popleft())
        except Exception as e:
            logger.warning(f"Streaming transcription failed ({e}); falling back to batch")
            await self.stop_processing_metrics()
            async for f in super().run_stt(audio):
                yield f
            return
        await self.stop_processing_metrics()

        lang_code = assert_given(self._settings.language)
        language = moonshine_language_to_frame_language(str(lang_code) if lang_code else None)
        if text:
            await self._handle_transcription(text, True, language)
            logger.debug(f"Transcription: [{text}]")
            yield TranscriptionFrame(text, self._user_id, time_now_iso8601(), language)


def _finish(stream) -> str:
    """Stop a stream, return its final text and free it (runs on the stream thread)."""
    try:
        transcript = stream.stop()
        return " ".join(line.text for line in transcript.lines).strip() if transcript else ""
    finally:
        stream.close()
