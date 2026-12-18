"""Tests for the Buddy CLI entrypoints."""

from __future__ import annotations

import struct
import sys
import types

from click.testing import CliRunner

from buddy.cli import _extract_utterance, _resolve_input_device, _should_stop_voice, main


class _StubResult:
    def __init__(self, response: str = "Voice response") -> None:
        self.response = response
        self.routing_decision = type("Decision", (), {"value": "fast_path"})()
        self.awaiting_approval = False
        self.pending_step = None


class _StubEngine:
    async def process(self, message: str, *, session_id: str, ctx=None):
        _ = message, session_id, ctx
        return _StubResult(response="Hello from voice mode")


def test_voice_text_mode(monkeypatch):
    monkeypatch.setattr("buddy.cli._build_engine", lambda: _StubEngine())

    runner = CliRunner()
    result = runner.invoke(main, ["voice", "--text", "hello", "--no-playback"])

    assert result.exit_code == 0
    assert "Hello from voice mode" in result.output


def test_voice_list_input_devices_does_not_require_numpy(monkeypatch):
    fake_sounddevice = types.ModuleType("sounddevice")
    fake_sounddevice.default = type("Default", (), {"device": (-1, -1)})()
    fake_sounddevice.query_devices = lambda: [
        {"name": "Mic A", "max_input_channels": 2},
        {"name": "Mic B", "max_input_channels": 1},
    ]
    monkeypatch.setitem(sys.modules, "sounddevice", fake_sounddevice)

    runner = CliRunner()
    result = runner.invoke(main, ["voice", "--list-input-devices"])

    assert result.exit_code == 0
    assert "Available microphone input devices" in result.output
    assert "Mic A" in result.output


def test_voice_command_listed_in_help():
    runner = CliRunner()
    result = runner.invoke(main, ["--help"])

    assert result.exit_code == 0
    assert "voice" in result.output


def test_extract_utterance_stops_on_silence():
    voiced_sample = struct.pack("<160h", *([1200] * 160))
    silent_sample = struct.pack("<160h", *([0] * 160))

    audio = _extract_utterance(
        [voiced_sample, voiced_sample, silent_sample, silent_sample],
        threshold=0.01,
        silence_frames=2,
    )

    assert audio.startswith(voiced_sample)
    assert audio.endswith(silent_sample)
    assert len(audio) == len(voiced_sample) * 4


def test_should_stop_voice_accepts_exit_phrases():
    assert _should_stop_voice("exit")
    assert _should_stop_voice("Quit")
    assert _should_stop_voice("stop")
    assert not _should_stop_voice("hello buddy")


def test_resolve_input_device_prefers_default_input():
    class FakeSoundDevice:
        class default:
            device = (3, 4)

        @staticmethod
        def query_devices():
            return [
                {"name": "Speakers", "max_input_channels": 0},
                {"name": "Mic A", "max_input_channels": 2},
                {"name": "Mic B", "max_input_channels": 1},
            ]

    assert _resolve_input_device(FakeSoundDevice, None) == 3


def test_resolve_input_device_falls_back_to_first_input():
    class FakeSoundDevice:
        class default:
            device = (-1, -1)

        @staticmethod
        def query_devices():
            return [
                {"name": "Speaker", "max_input_channels": 0},
                {"name": "Mic A", "max_input_channels": 1},
            ]

    assert _resolve_input_device(FakeSoundDevice, None) == 1


def test_resolve_input_device_honours_explicit_value():
    class FakeSoundDevice:
        class default:
            device = (-1, -1)

        @staticmethod
        def query_devices():
            return []

    assert _resolve_input_device(FakeSoundDevice, "USB Mic") == "USB Mic"
