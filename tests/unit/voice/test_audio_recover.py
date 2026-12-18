"""When Windows kills the speaker stream, Buddy reopens it instead of going silent."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from buddy.voice import audio_recover as ar

pytestmark = pytest.mark.unit


class FakeStream:
    def __init__(self, dead=False):
        self.dead, self.written, self.closed = dead, [], False

    def write(self, data):
        if self.dead:
            raise OSError(-9988, "Stream closed")
        self.written.append(data)

    def stop_stream(self):
        pass

    def close(self):
        self.closed = True

    def start_stream(self):
        pass


class FakePyAudio:
    def __init__(self, fail_opens=0):
        self.opened, self.fail_opens = [], fail_opens

    def get_format_from_width(self, w):
        return w

    def open(self, **kw):
        if self.fail_opens:
            self.fail_opens -= 1
            raise OSError(-9996, "Invalid input device")
        s = FakeStream()
        self.opened.append(s)
        return s


def make_out(stream, pa):
    out = SimpleNamespace(
        _out_stream=stream,
        _py_audio=pa,
        sample_rate=24000,
        _params=SimpleNamespace(audio_out_channels=1, output_device_index=None),
    )

    async def write_audio_frame(frame):
        await asyncio.sleep(0)
        out._out_stream.write(frame.audio)
        return True

    out.write_audio_frame = write_audio_frame
    return ar.make_output_resilient(out)


def frame(b=b"\x00\x00"):
    return SimpleNamespace(audio=b)


async def test_a_dead_stream_is_reopened_and_the_chunk_still_plays():
    dead, pa = FakeStream(dead=True), FakePyAudio()
    out = make_out(dead, pa)
    assert await out.write_audio_frame(frame(b"abc")) is True
    assert dead.closed and len(pa.opened) == 1 and pa.opened[0].written == [b"abc"]
    assert (
        await out.write_audio_frame(frame(b"def")) is True
    )  # and later chunks go to the new stream
    assert pa.opened[0].written == [b"abc", b"def"]


async def test_a_healthy_stream_is_left_alone():
    ok, pa = FakeStream(), FakePyAudio()
    out = make_out(ok, pa)
    assert await out.write_audio_frame(frame()) is True and pa.opened == []


async def test_when_it_cannot_reopen_it_stays_quiet_and_keeps_trying_later(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(ar.time, "monotonic", lambda: clock[0])
    pa = FakePyAudio(fail_opens=1)
    out = make_out(FakeStream(dead=True), pa)
    assert await out.write_audio_frame(frame()) is False  # reopen failed: no exception, no spam
    assert (
        await out.write_audio_frame(frame()) is False
    )  # inside the retry window: dropped without trying
    assert pa.opened == []
    clock[0] += ar.RETRY_AFTER + 1
    assert await out.write_audio_frame(frame(b"later")) is True  # the device is back
    assert pa.opened[0].written == [b"later"]
