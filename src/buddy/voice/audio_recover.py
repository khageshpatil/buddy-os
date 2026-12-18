"""Brings the speaker back when Windows kills its audio stream.

Pipecat opens the speaker once at start-up. If Windows invalidates that stream (a driver hiccup, sleep and
wake, an audio-service restart, a device change) every later write fails with "[Errno -9988] Stream closed"
and Buddy talks to nobody until you restart it. This reopens the stream and retries the chunk, at most once
every few seconds, and logs one line instead of one error per 60 ms chunk.
"""

from __future__ import annotations

import contextlib
import time
from typing import Any

from loguru import logger

from buddy.voice.events import bus

RETRY_AFTER = 3.0  # seconds between reopen attempts


def make_output_resilient(out: Any) -> Any:
    """Wrap `out.write_audio_frame` (a pipecat LocalAudioOutputTransport) so a dead stream is reopened."""
    original = out.write_audio_frame
    state = {"last_try": 0.0, "dead": False}

    def reopen() -> bool:
        stream = out._out_stream
        with contextlib.suppress(Exception):
            if stream:
                stream.stop_stream()
        with contextlib.suppress(Exception):
            if stream:
                stream.close()
        p = out._py_audio
        out._out_stream = p.open(
            format=p.get_format_from_width(2),
            channels=out._params.audio_out_channels,
            rate=out.sample_rate,
            output=True,
            output_device_index=out._params.output_device_index,
        )
        out._out_stream.start_stream()
        return True

    async def write(frame):
        if state["dead"] and time.monotonic() - state["last_try"] < RETRY_AFTER:
            return False  # still broken: drop the chunk quietly instead of logging an error for it
        try:
            ok = await original(frame)
            if state["dead"]:
                state["dead"] = False
                logger.info("Speaker is working again")
            return ok
        except OSError as e:
            state["last_try"] = time.monotonic()
            first = not state["dead"]
            state["dead"] = True
            if first:
                logger.warning(f"Speaker stream failed ({e}); reopening it")
                bus.emit("audio", status="reopening")
            try:
                reopen()
                ok = await original(frame)  # the chunk that failed still gets played
                state["dead"] = False
                logger.info("Speaker reopened")
                bus.emit("audio", status="ok")
                return ok
            except Exception as e2:
                if first:
                    logger.error(
                        f"Couldn't reopen the speaker ({e2}). Check your audio device, then restart Buddy."
                    )
                return False

    out.write_audio_frame = write
    return out
