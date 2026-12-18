"""Tests for energy-based voice activity detection."""

from __future__ import annotations

import struct

from buddy.services.vad import EnergyVAD, rms_energy, split_into_speech_segments


def _frame(value: int, samples: int = 160) -> bytes:
    return struct.pack(f"<{samples}h", *([value] * samples))


def test_rms_energy_handles_silence_and_signal():
    assert rms_energy(b"") == 0.0
    assert rms_energy(_frame(0)) == 0.0
    assert rms_energy(_frame(16_384)) == 0.5


def test_vad_emits_segment_completion_after_trailing_silence():
    vad = EnergyVAD(threshold=0.01, speech_frames=2, silence_frames=2)
    voiced, silent = _frame(1_000), _frame(0)

    assert not vad.process(voiced)
    assert vad.is_speaking is False
    assert not vad.process(voiced)
    assert vad.is_speaking is True
    assert not vad.process(silent)
    assert vad.process(silent)
    assert vad.is_speaking is False


def test_split_into_speech_segments_returns_completed_utterance():
    voiced, silent = _frame(1_000), _frame(0)
    segments = split_into_speech_segments(
        voiced + voiced + voiced + silent + silent,
        frame_size=160,
        threshold=0.01,
        silence_frames=2,
    )

    assert segments == [voiced + voiced + voiced + silent + silent]
