"""The dashboard, end to end: a real server on a free port, a real HTTP client and a real WebSocket client."""

from __future__ import annotations

import asyncio
import contextlib
import json
import socket
import time

import pytest

pytest.importorskip("claude_agent_sdk")
httpx = pytest.importorskip("httpx")
ws_client = pytest.importorskip("websockets.asyncio.client")

import buddy.voice.worker as worker_mod  # noqa: E402
from buddy.voice import dashboard as dash  # noqa: E402
from buddy.voice.events import bus  # noqa: E402

pytestmark = pytest.mark.unit


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FakeWorker:
    def __init__(self):
        self.tasks: dict[int, worker_mod.Task] = {}
        self.answers: list[tuple[int, bool]] = []
        self.cancelled: list[int] = []

    def add(self, **kw):
        t = worker_mod.Task(
            len(self.tasks) + 1, kw.pop("instructions", "read the readme"), "D:/Projects/Demo", **kw
        )
        self.tasks[t.id] = t
        return t

    def answer_approval(self, task_id, approve):
        self.answers.append((task_id, approve))
        return task_id in self.tasks

    async def cancel(self, task_id):
        self.cancelled.append(task_id)
        return True


class FakeMemory:
    def profile(self):
        return "- user prefers dark mode\n- Priya is the user's sister"

    def recall(self, query, limit=5):
        return [{"kind": "episodic", "memory": f"We talked about {query} yesterday", "score": 0.9}]


@pytest.fixture
async def server(tmp_path):
    port = free_port()
    worker = FakeWorker()
    d = dash.Dashboard(
        {"port": port},
        data_dir=tmp_path,
        worker=worker,
        memory=FakeMemory(),
        name="Buddy",
        info={"brain": "claude-haiku-5-5"},
    )
    d.observer = dash.DashboardObserver()
    notes: list[str] = []
    d.note = notes.append
    task = asyncio.create_task(d.serve())
    for _ in range(100):  # wait for it to listen
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            await asyncio.sleep(0.05)
    d.test_worker, d.test_notes = worker, notes
    yield d
    d._server.should_exit = True  # a clean stop, like Buddy quitting
    await asyncio.wait_for(task, 10)


def base(d):
    return f"http://127.0.0.1:{d.port}"


@contextlib.asynccontextmanager
async def login(d):
    async with httpx.AsyncClient(base_url=base(d), follow_redirects=False) as c:
        r = await c.get("/", params={"t": d.token})
        assert r.status_code == 303 and dash.COOKIE in r.headers["set-cookie"]
        assert "samesite=strict" in r.headers["set-cookie"].lower()
        assert "httponly" in r.headers["set-cookie"].lower()
        yield c


# ── auth ──
async def test_nothing_works_without_the_token(server):
    async with httpx.AsyncClient(base_url=base(server)) as c:
        assert (await c.get("/")).status_code == 401
        assert (await c.get("/api/insights")).status_code == 401
        assert (await c.get("/", params={"t": "wrong"})).status_code == 401
        assert (await c.post("/api/tasks/1/approve", headers={"X-Buddy": "1"})).status_code == 401


async def test_the_page_loads_with_the_token_and_sets_a_strict_cookie(server):
    async with login(server) as c:
        r = await c.get("/")
        assert (
            r.status_code == 200
            and "<title>Buddy</title>" in r.text
            and r.headers["cache-control"] == "no-store"
        )


async def test_a_rebinding_host_is_refused(server):
    async with login(server) as c:
        assert (
            await c.get("/api/insights", headers={"Host": "evil.example.com"})
        ).status_code == 401


async def test_changing_things_needs_the_custom_header(server):
    worker = server.test_worker
    worker.add()
    async with login(server) as c:
        assert (
            await c.post("/api/tasks/1/approve")
        ).status_code == 403  # what a hostile web page could send
        assert worker.answers == []
        r = await c.post("/api/tasks/1/approve", headers={"X-Buddy": "1"})
        assert r.json() == {"ok": True} and worker.answers == [(1, True)]


async def test_a_page_on_another_origin_cannot_open_the_socket(server):
    cookie = f"{dash.COOKIE}={server.token}"
    with pytest.raises(Exception):
        async with ws_client.connect(
            f"ws://127.0.0.1:{server.port}/ws",
            additional_headers={"Cookie": cookie, "Origin": "http://evil.example.com"},
        ):
            pass
    with pytest.raises(Exception):
        async with ws_client.connect(f"ws://127.0.0.1:{server.port}/ws"):
            pass


# ── live stream ──
async def test_a_client_gets_a_snapshot_then_live_events(server):
    server.test_worker.add()
    bus.emit("route", path="fast", via="time", said="It's 3:05 PM.", ms=12)
    cookie = f"{dash.COOKIE}={server.token}"
    async with ws_client.connect(
        f"ws://127.0.0.1:{server.port}/ws",
        additional_headers={"Cookie": cookie, "Origin": base(server)},
    ) as ws:
        snap = json.loads(await ws.recv())
        assert (
            snap["type"] == "snapshot"
            and snap["name"] == "Buddy"
            and snap["info"]["brain"] == "claude-haiku-5-5"
        )
        assert snap["facts"] == ["user prefers dark mode", "Priya is the user's sister"]
        assert snap["tasks"][0]["instructions"] == "read the readme"
        assert any(e["kind"] == "route" and e["said"] == "It's 3:05 PM." for e in snap["events"])
        bus.emit("heard", text="hey buddy what time is it", awake=True)
        got = json.loads(await asyncio.wait_for(ws.recv(), 3))
        assert got == {
            "type": "event",
            "event": {**got["event"], "kind": "heard", "text": "hey buddy what time is it"},
        }


async def test_approve_deny_cancel_from_the_page_tell_the_voice_brain(server):
    for _ in range(3):
        server.test_worker.add()
    async with login(server) as c:
        h = {"X-Buddy": "1"}
        await c.post("/api/tasks/1/deny", headers=h)
        await c.post("/api/tasks/2/cancel", headers=h)
        assert (await c.post("/api/tasks/3/explode", headers=h)).status_code == 404
    assert server.test_worker.answers == [(1, False)] and server.test_worker.cancelled == [2]
    assert server.test_notes == [
        "The user denied task 1's request from the dashboard.",
        "The user cancelled task 2 from the dashboard.",
    ]


async def test_search_covers_facts_memories_and_tasks(server):
    server.test_worker.add(instructions="summarise the dashboard design")
    async with login(server) as c:
        j = (await c.get("/api/search", params={"q": "dashboard"})).json()
        assert j["memories"][0]["memory"] == "We talked about dashboard yesterday"
        assert [t["instructions"] for t in j["tasks"]] == ["summarise the dashboard design"]
        assert (await c.get("/api/search", params={"q": "sister"})).json()["facts"] == [
            "Priya is the user's sister"
        ]
        assert (await c.get("/api/search", params={"q": " "})).json() == {
            "memories": [],
            "tasks": [],
            "facts": [],
        }


async def test_history_keeps_numbers_never_words(server):
    bus.emit("route", path="claude", said="my secret reply", ms=900, via=None)
    bus.emit("heard", text="room conversation", awake=True)
    bus.emit("tokens", new_input=10, cached_input=20, output=5, calls=1)
    bus.emit(
        "task",
        id=1,
        status="done",
        seconds=3,
        model="m",
        cost_usd=0.01,
        result="secret result",
        instructions="secret",
        cwd="D:/x",
    )
    await asyncio.sleep(0.3)
    text = (server.dir / "history.jsonl").read_text("utf-8")
    assert "secret" not in text and "room conversation" not in text
    kinds = [json.loads(line)["kind"] for line in text.splitlines()]
    assert kinds == ["route", "tokens", "task"]


# ── pure pieces ──
def test_insights_adds_up():
    t = time.time()
    ev = [
        {"t": t - 50, "kind": "tokens", "new_input": 400, "cached_input": 3000, "output": 60},
        {"t": t - 49, "kind": "route", "path": "claude", "ms": 1900},
        {"t": t - 40, "kind": "route", "path": "fast", "via": "time", "ms": 15},
        {"t": t - 30, "kind": "route", "path": "fast", "via": "open", "ms": 25},
        {"t": t - 20, "kind": "task", "status": "done", "cost_usd": 0.02},
        {"t": t - 20, "kind": "task", "status": "running"},
        {"t": t - 10, "kind": "desktop", "action": "look"},
        {
            "t": t - 9,
            "kind": "latency",
            "total": 2.0,
            "parts": [{"label": "claude", "secs": 1.2}, {"label": "voice", "secs": 0.4}],
        },
        {"t": t - 86400 * 40, "kind": "route", "path": "claude", "ms": 100},  # too old
    ]
    r = dash.insights(ev, days=7, now=t)
    assert (r["replies"], r["fast"], r["claude"], r["fast_share"]) == (3, 2, 1, 67)
    assert r["tokens"] == {"new": 400, "cached": 3000, "out": 60}
    assert r["latency"]["claude"]["p50"] == 1900 and r["latency"]["fast"]["p50"] in (15, 25)
    assert r["tasks"] == {"finished": 1, "failed": 0, "cost_usd": 0.02}
    assert r["actions"] == {"look": 1} and r["stages"][0] == {
        "label": "claude",
        "secs": 1.2,
        "n": 1,
    }
    assert dash.insights([], days=7, now=t)["fast_share"] == 0


def test_latency_lines_are_parsed():
    e = dash.latency_event(
        1.9,
        [
            "0.310s  transcription   [MoonshineSTTService#0]",
            "1.200s  llm inference",
            "0.050s  endpointing wait",
            "junk",
        ],
    )
    assert e["parts"] == [
        {"label": "speech-to-text", "secs": 0.31},
        {"label": "claude", "secs": 1.2},
        {"label": "turn end", "secs": 0.05},
    ]


def test_history_file_is_trimmed_to_the_retention_window(tmp_path):
    f = tmp_path / "h.jsonl"
    now = time.time()
    f.write_text(
        json.dumps({"t": now - 86400 * 90, "kind": "route"})
        + "\n"
        + json.dumps({"t": now, "kind": "route"})
        + "\nnot json\n",
        "utf-8",
    )
    assert len(dash.load_history(f)) == 1
    assert len(f.read_text("utf-8").splitlines()) == 1
    assert dash.load_history(tmp_path / "missing.jsonl") == []


# ── the app-style window ──
class _Win:
    def __init__(self, title="Buddy", app="msedge", hwnd=77):
        self.title, self.app, self.hwnd = title, app, hwnd


def test_an_open_dashboard_window_is_brought_forward_not_duplicated(monkeypatch):
    import buddy.voice.desktop as desktop

    focused, launched = [], []
    monkeypatch.setattr(desktop, "list_windows", lambda: [_Win("Other", "code", 1), _Win()])
    monkeypatch.setattr(desktop, "focus", focused.append)
    monkeypatch.setattr(dash.subprocess, "Popen", lambda *a, **k: launched.append(a))
    assert dash.show_window("http://x/?t=1", "Buddy") == "focused"
    assert focused == [77] and launched == []


def test_a_normal_browser_tab_named_buddy_is_not_mistaken_for_the_window(monkeypatch):
    import buddy.voice.desktop as desktop

    launched = []
    monkeypatch.setattr(desktop, "list_windows", lambda: [_Win("Buddy - Microsoft Edge")])
    monkeypatch.setattr(dash, "_browser", lambda: "C:/edge.exe")
    monkeypatch.setattr(dash.subprocess, "Popen", lambda cmd, **k: launched.append((cmd, k)))
    assert dash.show_window("http://127.0.0.1:1/?t=1", "Buddy") == "opened"
    cmd, kw = launched[0]
    assert (
        cmd[:2] == ["C:/edge.exe", "--app=http://127.0.0.1:1/?t=1"]
        and kw["startupinfo"].wShowWindow == 1
    )


def test_starting_minimized_asks_for_a_minimized_start_without_stealing_focus(monkeypatch):
    import buddy.voice.desktop as desktop

    launched = []
    monkeypatch.setattr(desktop, "list_windows", lambda: [])
    monkeypatch.setattr(dash, "_browser", lambda: "C:/edge.exe")
    monkeypatch.setattr(dash.subprocess, "Popen", lambda cmd, **k: launched.append(k))
    monkeypatch.setattr(dash.time, "sleep", lambda s: None)
    assert dash.show_window("http://x/", "Buddy", minimized=True) == "opened"
    assert launched[0]["startupinfo"].wShowWindow == 7  # SW_SHOWMINNOACTIVE


def test_without_edge_or_chrome_it_falls_back_to_the_default_browser(monkeypatch):
    import buddy.voice.desktop as desktop

    opened = []
    monkeypatch.setattr(desktop, "list_windows", lambda: [])
    monkeypatch.setattr(dash, "_browser", lambda: None)
    monkeypatch.setattr(dash.webbrowser, "open", opened.append)
    assert dash.show_window("http://x/", "Buddy") == "tab" and opened == ["http://x/"]


def test_window_modes(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(dash.webbrowser, "open", opened.append)
    d = dash.Dashboard(
        {"port": 1, "window": "tab"},
        data_dir=tmp_path,
        worker=FakeWorker(),
        memory=None,
        name="Buddy",
    )
    assert d.open_window() == "tab" and opened == [d.url]
    assert (
        dash.Dashboard(
            {"port": 1}, data_dir=tmp_path, worker=FakeWorker(), memory=None, name="Buddy"
        ).mode
        == "app"
    )
