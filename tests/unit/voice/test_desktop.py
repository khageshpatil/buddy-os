"""Buddy's eyes and hands. Logic is tested for real; anything that would touch the live desktop is faked."""

from __future__ import annotations

import pytest

pytest.importorskip("claude_agent_sdk")
pytest.importorskip("win32api")

from buddy.voice import desktop as dk
from buddy.voice import fastpath

pytestmark = pytest.mark.unit


def mon(n, left, primary=False, width=1920):
    return dk.Monitor(n, n, left, 0, left + width, 1080, (left, 0, left + width, 1040), primary)


TWO = [mon(1, 0, True), mon(2, 1920)]


# ── keys ──
def test_key_combos_parse():
    assert dk.parse_keys("ctrl+l enter") == [[0x11, ord("L")], [0x0D]]
    assert dk.parse_keys("ctrl+shift+t") == [[0x11, 0x10, ord("T")]]
    assert dk.parse_keys("f5") == [[0x74]]
    assert dk.parse_keys("playpause") == [[0xB3]]
    assert dk.parse_keys("Volume Up".replace(" ", "")) == [[0xAF]]


@pytest.mark.parametrize("bad", ["", "ctrl+flurb", "banana"])
def test_unknown_keys_are_a_spoken_error_not_a_crash(bad):
    with pytest.raises(dk.DesktopError):
        dk.parse_keys(bad)


# ── monitors ──
@pytest.mark.parametrize(
    ("spec", "current", "want"),
    [
        ("second", 1, 2), ("2", 1, 2), ("my second monitor", 1, 2), ("left", 2, 1), ("the right screen", 1, 2),
        ("primary", 2, 1), ("other", 1, 2), ("other", 2, 1), ("external", 1, 2), (1, 2, 1),
    ],
)  # fmt: skip
def test_monitor_names(spec, current, want):
    assert dk.pick_monitor(spec, TWO, current).n == want


def test_monitor_errors_are_sayable():
    with pytest.raises(dk.DesktopError, match="only 2"):
        dk.pick_monitor("third", TWO)
    with pytest.raises(dk.DesktopError, match="only one"):
        dk.pick_monitor("other", TWO[:1])
    with pytest.raises(dk.DesktopError):
        dk.pick_monitor("banana", TWO)


# ── finding apps: strict on purpose ──
NAMES = [
    "spotify",
    "google chrome",
    "visual studio code",
    "microsoft edge",
    "whatsapp",
    "notepad++",
    "paint 3d",
]


@pytest.mark.parametrize(
    ("spoken", "want"),
    [
        ("spotify", "spotify"), ("the Spotify app", "spotify"), ("chrome", "google chrome"),
        ("visual studio code", "visual studio code"), ("edge", "microsoft edge"), ("whatsap", "whatsapp"),
        ("notepad++", "notepad++"), ("door", None), ("it", None), ("sesame", None), ("", None),
    ],
)  # fmt: skip
def test_app_matching(spoken, want):
    assert dk.best_match(spoken, NAMES) == want


def test_norm():
    assert dk.norm("The Spotify App!") == "spotify"
    assert dk.norm("  my   terminal ") == "terminal"


# ── youtube ──
def test_youtube_result_parsing():
    html = (
        'junk {"videoRenderer":{"videoId":"dQw4w9WgXcQ","thumbnail":{"x":1},'
        '"title":{"runs":[{"text":"Never Gonna \\"Give\\" You Up \\u2013 Live"}]},"x":2}'
    )
    assert dk.parse_youtube_results(html) == {
        "id": "dQw4w9WgXcQ",
        "title": 'Never Gonna "Give" You Up \u2013 Live',
    }
    assert dk.parse_youtube_results('"videoId":"abcdefghijk"')["id"] == "abcdefghijk"
    assert dk.parse_youtube_results("nothing here") is None


# ── a Desktop with the Windows calls faked ──
class FakeDesk(dk.Desktop):
    def __init__(self, **kw):
        super().__init__({"allow_input": kw.pop("allow_input", True)})
        self.calls = []

    def media(self, key, times=1):
        self.calls.append(("media", key, times))

    def window(self, action, title="", monitor=""):
        if monitor == "banana":
            raise dk.DesktopError("I don't know which monitor 'banana' is.")
        self.calls.append(("window", action, title, monitor))
        return f"{action} {title or 'front'}"

    def play_video(self, query):
        self.calls.append(("play", query))
        return {"id": "x" * 11, "title": f"A video about {query}"}


def test_input_can_be_switched_off():
    d = dk.Desktop({"allow_input": False})
    with pytest.raises(dk.DesktopError, match="turned off"):
        d.keyboard(text="hello")
    with pytest.raises(dk.DesktopError, match="turned off"):
        d.pointer("click", 1, 1)


def test_the_pointer_needs_a_screenshot_first():
    with pytest.raises(dk.DesktopError, match="look at the screen"):
        dk.Desktop({}).pointer("click", 10, 10)


def test_screenshot_is_scaled_and_coordinates_map_back(monkeypatch):
    from PIL import Image

    d = dk.Desktop({"screenshot_width": 960})
    monkeypatch.setattr(dk, "monitors", lambda: TWO)
    monkeypatch.setattr(dk.win32gui, "GetForegroundWindow", lambda: 0)
    monkeypatch.setattr(
        d, "_grab", lambda bbox: Image.new("RGB", (bbox[2] - bbox[0], bbox[3] - bbox[1]), "white")
    )
    shot = d.screenshot("second")
    assert (shot["width"], shot["height"], shot["monitor"], shot["monitors"]) == (960, 540, 2, 2)
    assert d._to_screen(480, 270) == (1920 + 960, 540)  # centre of monitor 2 in real pixels


async def run(text, desk, opened=None):
    def opener(target, apps):  # like the real one: only things that exist
        (opened if opened is not None else []).append(target)
        return target in ("spotify", "youtube.com")

    return await fastpath.route(
        text,
        name="Buddy",
        worker=type("W", (), {"tasks": {}})(),
        apps={},
        opener=opener,
        desktop=desk,
    )


@pytest.mark.parametrize(
    ("text", "call"),
    [
        ("Hey Buddy, pause", ("media", "playpause", 1)),
        ("pause the music", ("media", "playpause", 1)),
        ("resume", ("media", "playpause", 1)),
        ("next song", ("media", "nexttrack", 1)),
        ("volume up", ("media", "volumeup", 5)),
        ("turn it down", ("media", "volumedown", 5)),
        ("mute", ("media", "mute", 1)),
        ("play lofi beats on youtube", ("play", "lofi beats")),
        ("move this window to the other monitor", ("window", "move", "", "other")),
        ("move chrome to my second monitor", ("window", "move", "chrome", "second")),
        ("send this to the left screen", ("window", "move", "", "left")),
        ("maximize this window", ("window", "maximize", "", "")),
        ("snap to the left", ("window", "snap_left", "", "")),
    ],
)
async def test_desktop_commands_need_no_claude(text, call):
    desk = FakeDesk()
    fast = await run(text, desk)
    assert fast is not None, text
    assert desk.calls == [call]


@pytest.mark.parametrize(
    "text",
    [
        "pause the meeting for five minutes",
        "play me something nice",
        "play some music",
        "move the cursor to the left",
        "send the report to the team",
        "stop",
        "snap",
        "volume",
        "what is on my screen",
        "open the door",
    ],
)
async def test_everything_else_still_goes_to_claude(text):
    desk = FakeDesk()
    assert await run(text, desk) is None
    assert desk.calls == []


async def test_commands_do_nothing_when_the_desktop_is_off():
    assert await run("pause", None) is None
    assert await run("play lofi on youtube", None) is None


async def test_a_refusal_buddy_can_explain_is_spoken():
    fast = await run("move this to the banana monitor", FakeDesk())
    assert fast and "banana" in fast.say


async def test_an_unexpected_bug_hands_over_to_claude():
    class Broken(FakeDesk):
        def media(self, key, times=1):
            raise RuntimeError("boom")

    assert await run("pause", Broken()) is None


async def test_open_tries_any_app_when_the_desktop_is_on_and_falls_back_when_it_cannot():
    opened = []
    assert (await run("open spotify", FakeDesk(), opened)).kind == "open"
    assert opened == ["spotify"]
    assert await run("open it", FakeDesk(), opened) is None  # not an app
    assert await run("open spotify", None, []) is None  # desktop off: only [apps] and domains
