"""
Buddy — Voice Activity Detection (VAD) Utilities.

Simple energy-based and WebRTC VAD wrapper for detecting speech segments
in an audio stream. Used by the CLI voice input loop and the WebSocket
voice route to determine when the user has finished speaking.

Both detectors operate on raw 16-bit PCM mono frames.
"""

from __future__ import annotations

import struct


def rms_energy(pcm_frame: bytes, sample_width: int = 2) -> float:
    """
    Compute the Root Mean Square energy of a PCM audio frame.

    Args:
        pcm_frame:    Raw PCM bytes (little-endian signed integers).
        sample_width: Bytes per sample (default 2 = 16-bit).

    Returns:
        RMS energy in [0.0, 1.0] (normalised for 16-bit audio).
    """
    if not pcm_frame:
        return 0.0
    fmt = f"<{len(pcm_frame) // sample_width}h"
    samples = struct.unpack(fmt, pcm_frame[: len(pcm_frame) - len(pcm_frame) % sample_width])
    if not samples:
        return 0.0
    rms = (sum(s * s for s in samples) / len(samples)) ** 0.5
    return rms / 32768.0  # Normalise to [0, 1]


class EnergyVAD:
    """
    Simple energy-based Voice Activity Detector.

    Marks a frame as speech if its RMS energy exceeds a threshold.
    Uses a trailing silence counter to decide when speech has ended.

    Args:
        threshold:        Energy threshold (0.0–1.0). Default: 0.01.
        silence_frames:   Consecutive silent frames before speech end is declared.
        speech_frames:    Consecutive voiced frames required to declare speech start.
    """

    def __init__(
        self,
        threshold: float = 0.01,
        silence_frames: int = 30,
        speech_frames: int = 3,
    ) -> None:
        self._threshold = threshold
        self._silence_limit = silence_frames
        self._speech_limit = speech_frames

        self._is_speaking = False
        self._silent_count = 0
        self._voiced_count = 0

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking

    def process(self, frame: bytes) -> bool:
        """
        Process one audio frame and return True if speech is active.

        Args:
            frame: Raw 16-bit mono PCM bytes (any frame size).

        Returns:
            True when speech segment is complete (transition speaking → silent).
            False otherwise.
        """
        energy = rms_energy(frame)
        voiced = energy >= self._threshold

        if voiced:
            self._voiced_count += 1
            self._silent_count = 0
            if not self._is_speaking and self._voiced_count >= self._speech_limit:
                self._is_speaking = True
        else:
            self._silent_count += 1
            self._voiced_count = 0
            if self._is_speaking and self._silent_count >= self._silence_limit:
                self._is_speaking = False
                return True  # Speech segment complete

        return False

    def reset(self) -> None:
        self._is_speaking = False
        self._silent_count = 0
        self._voiced_count = 0


def split_into_speech_segments(
    audio: bytes,
    frame_size: int = 1600,
    sample_rate: int = 16000,
    *,
    threshold: float = 0.01,
    silence_frames: int = 30,
) -> list[bytes]:
    """
    Split raw PCM audio into speech segments using energy VAD.

    Args:
        audio:         Complete raw PCM bytes (16-bit mono).
        frame_size:    Samples per frame (default 1600 = 100ms at 16 kHz).
        sample_rate:   Audio sample rate.
        threshold:     Energy threshold for speech/silence classification.
        silence_frames: Consecutive silent frames to end a speech segment.

    Returns:
        List of speech segment byte strings.
    """
    vad = EnergyVAD(threshold=threshold, silence_frames=silence_frames)
    frame_bytes = frame_size * 2  # 16-bit = 2 bytes/sample
    segments: list[bytes] = []
    current_segment: list[bytes] = []

    for i in range(0, len(audio), frame_bytes):
        frame = audio[i : i + frame_bytes]
        if not frame:
            break
        if vad.is_speaking or rms_energy(frame) >= threshold:
            current_segment.append(frame)
        speech_ended = vad.process(frame)
        if speech_ended and current_segment:
            segments.append(b"".join(current_segment))
            current_segment = []

    # Flush any remaining speech
    if current_segment and vad.is_speaking:
        segments.append(b"".join(current_segment))

    return segments
