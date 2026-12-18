"""Buddy's dashboard: a local web page that shows what Buddy is doing, live.

Runs inside the voice process (no second program), on 127.0.0.1 only. It is fed by the event bus:
what the mic heard, which path answered (local fast-path or Claude), tokens, task progress, and every
screen action. From the page you can approve, deny or cancel a task without speaking, and search what
Buddy remembers.

Safety, because a page here can approve a command:
- it listens on loopback only, and rejects requests whose Host header isn't loopback (DNS rebinding);
- everything needs a secret token. The link Buddy prints carries it once and sets a SameSite=Strict cookie;
- changing things needs a custom header, which another website's page can't send without a CORS preflight.
- room conversation is never written to disk: the history file keeps numbers only (timings, tokens, counts).
"""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import time
import webbrowser
from collections import deque
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from loguru import logger
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    InputAudioRawFrame,
    InterruptionFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    TranscriptionFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.observers.base_observer import BaseObserver, FramePushed

from buddy.voice.events import bus

PAGE = Path(__file__).with_name("dashboard.html")
COOKIE = "buddy_dash"
KEEP_DAYS = 30
# What goes in the history file: numbers and labels only, never what was said or typed.
PERSIST = {"route", "tokens", "task", "latency", "desktop"}
PRIVATE = {"said", "text", "result", "instructions", "cwd", "detail", "heard", "user", "doing"}


# ───────────────────────────── pipeline observer ─────────────────────────────


class DashboardObserver(BaseObserver):
    """Turns pipeline frames into bus events: state (hearing / thinking / speaking), heard, level."""

    def __init__(self, mic_source: Any = None, awake_fn=lambda: True, **kwargs):
        super().__init__(**kwargs)
        self.mic_source, self.awake_fn = mic_source, awake_fn
        self.state = "idle"
        self._user = self._bot = self._llm = False
        self._seen: deque[int] = deque(
            maxlen=512
        )  # frames are reported at every hop; handle each once
        self._level_at = 0.0

    def _derive(self) -> str:
        if self._bot:
            return "speaking"
        if self._llm:
            return "thinking"
        return "hearing" if self._user else "idle"

    def _update(self) -> None:
        new = self._derive()
        if new != self.state:
            self.state = new
            bus.emit("state", state=new)

    async def on_push_frame(self, data: FramePushed):
        f = data.frame
        if isinstance(f, InputAudioRawFrame):
            now = time.monotonic()
            if data.source is self.mic_source and now - self._level_at > 0.12:
                self._level_at = now
                import numpy as np

                pcm = np.frombuffer(f.audio, dtype=np.int16).astype(np.float32)
                rms = float(np.sqrt(np.mean(pcm * pcm))) if pcm.size else 0.0
                level = min(1.0, max(0.0, (20 * float(np.log10(rms + 1e-6)) - 30) / 45))
                bus.emit("level", v=round(level, 2))
            return
        if f.id in self._seen:
            return
        self._seen.append(f.id)
        if isinstance(f, UserStartedSpeakingFrame):
            self._user = True
        elif isinstance(f, UserStoppedSpeakingFrame):
            self._user = False
        elif isinstance(f, BotStartedSpeakingFrame):
            self._bot = True
        elif isinstance(f, BotStoppedSpeakingFrame):
            self._bot = False
        elif isinstance(f, LLMFullResponseStartFrame):
            self._llm = True
        elif isinstance(f, (LLMFullResponseEndFrame, InterruptionFrame)):
            self._llm = False
        elif isinstance(f, TranscriptionFrame) and f.text.strip():
            bus.emit("heard", text=f.text.strip(), awake=bool(self.awake_fn()))
            return
        else:
            return
        self._update()


# ───────────────────────────── history and insights ─────────────────────────────


def persistable(event: dict) -> dict | None:
    if event["kind"] not in PERSIST:
        return None
    return {k: v for k, v in event.items() if k not in PRIVATE}


def load_history(path: Path, days: int = KEEP_DAYS) -> list[dict]:
    if not path.exists():
        return []
    cutoff = time.time() - days * 86400
    out = []
    for line in path.read_text("utf-8", errors="ignore").splitlines():
        with contextlib.suppress(ValueError):
            e = json.loads(line)
            if e.get("t", 0) >= cutoff:
                out.append(e)
    path.write_text("".join(json.dumps(e) + "\n" for e in out), "utf-8")  # trim what has aged out
    return out


def _pct(values: list[float], p: float) -> int | None:
    if not values:
        return None
    s = sorted(values)
    return round(s[min(len(s) - 1, int(p * len(s)))])


def insights(events: list[dict], days: int = 7, now: float | None = None) -> dict:
    """Aggregates for the Insights panel. Pure: give it events, get numbers back."""
    now = now or time.time()
    cutoff = now - days * 86400
    evs = [e for e in events if e.get("t", 0) >= cutoff]
    day = lambda t: time.strftime("%Y-%m-%d", time.localtime(t))  # noqa: E731

    replies, pending_tokens = [], None
    for e in evs:
        if e["kind"] == "tokens":
            pending_tokens = e
        elif e["kind"] == "route":
            r = {
                "t": e["t"],
                "path": e.get("path", "claude"),
                "ms": e.get("ms"),
                "via": e.get("via"),
            }
            if e.get("path") != "fast" and pending_tokens:
                r["new"] = pending_tokens.get("new_input", 0)
                r["cached"] = pending_tokens.get("cached_input", 0)
                r["out"] = pending_tokens.get("output", 0)
                pending_tokens = None
            replies.append(r)

    per_day: dict[str, dict[str, int]] = {}
    for r in replies:
        d = per_day.setdefault(
            day(r["t"]), {"fast": 0, "claude": 0, "new": 0, "cached": 0, "out": 0}
        )
        d["fast" if r["path"] == "fast" else "claude"] += 1
        d["new"] += r.get("new", 0)
        d["cached"] += r.get("cached", 0)
        d["out"] += r.get("out", 0)

    fast_ms = [r["ms"] for r in replies if r["path"] == "fast" and r["ms"] is not None]
    claude_ms = [r["ms"] for r in replies if r["path"] != "fast" and r["ms"] is not None]
    done = [
        e for e in evs if e["kind"] == "task" and e.get("status") in ("done", "failed", "cancelled")
    ]
    actions: dict[str, int] = {}
    for e in evs:
        if e["kind"] == "desktop":
            actions[e.get("action", "?")] = actions.get(e.get("action", "?"), 0) + 1
    stages: dict[str, list[float]] = {}
    for e in [e for e in evs if e["kind"] == "latency"][-30:]:
        for p in e.get("parts", []):
            stages.setdefault(p["label"], []).append(p["secs"])
    n = len(replies)
    fast_n = sum(1 for r in replies if r["path"] == "fast")
    return {
        "days": days,
        "replies": n,
        "fast": fast_n,
        "claude": n - fast_n,
        "fast_share": round(100 * fast_n / n) if n else 0,
        "latency": {
            "fast": {"p50": _pct(fast_ms, 0.5), "p95": _pct(fast_ms, 0.95)},
            "claude": {"p50": _pct(claude_ms, 0.5), "p95": _pct(claude_ms, 0.95)},
        },
        "tokens": {k: sum(r.get(k, 0) for r in replies) for k in ("new", "cached", "out")},
        "per_day": [{"day": d, **v} for d, v in sorted(per_day.items())],
        "recent": replies[-40:],
        "stages": [
            {"label": k, "secs": round(sum(v) / len(v), 3), "n": len(v)} for k, v in stages.items()
        ],
        "tasks": {
            "finished": len(done),
            "failed": sum(1 for e in done if e["status"] == "failed"),
            "cost_usd": round(sum(e.get("cost_usd") or 0 for e in done), 4),
        },
        "actions": actions,
    }


_STAGE = re.compile(r"^\s*([\d.]+)s\s+(.+?)(?:\s+\[.*\])?\s*$")


def latency_event(total: float, lines: list[str]) -> dict:
    """'0.310s  transcription   [MoonshineSTTService#0]' -> {'label': 'speech-to-text', 'secs': 0.31}."""
    short = {
        "endpointing wait": "turn end",
        "transcription": "speech-to-text",
        "llm inference": "claude",
        "speech synthesis": "voice",
    }
    parts = []
    for line in lines:
        if m := _STAGE.match(line):
            parts.append(
                {
                    "label": short.get(m[2].strip().lower(), m[2].strip().lower()),
                    "secs": float(m[1]),
                }
            )
    return {"total": round(total, 3), "parts": parts}


# ───────────────────────────── the window ─────────────────────────────


def _browser() -> str | None:
    """Edge ships with Windows; Chrome is the fallback. Both can show a page as a stand-alone app window."""
    roots = [os.environ.get(v, "") for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    for tail in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
        for root in roots:
            if root and (p := Path(root) / tail).exists():
                return str(p)
    return shutil.which("msedge") or shutil.which("chrome")


def _find_window(title: str):
    from buddy.voice.desktop import list_windows

    # An app-style window is titled exactly after the page. A normal tab says "Buddy - Microsoft Edge".
    return next(
        (w for w in list_windows() if w.title == title and w.app in ("msedge", "chrome")), None
    )


def show_window(url: str, title: str, *, minimized: bool = False, foreground: bool = True) -> str:
    """Show the dashboard as its own window: reuse the one that's open, else start one.

    Returns "focused", "opened" or "tab" (no Edge/Chrome found: opened in the default browser).
    Blocks for a moment while the window appears, so call it from a thread.
    """
    try:
        w = _find_window(title)
    except Exception:
        w = None
    if w:
        if foreground:
            from buddy.voice.desktop import focus

            focus(w.hwnd)
        return "focused"
    exe = _browser()
    if not exe:
        webbrowser.open(url)
        return "tab"
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = (
        7 if minimized else 1
    )  # SW_SHOWMINNOACTIVE: appears in the taskbar, steals no focus
    subprocess.Popen([exe, f"--app={url}", "--window-size=1320,900"], startupinfo=info)  # noqa: S603
    if minimized:  # the browser may ignore the start-up hint when it is already running
        import win32con
        import win32gui

        for _ in range(60):
            time.sleep(0.15)
            if w := _find_window(title):
                if not win32gui.IsIconic(w.hwnd):
                    win32gui.ShowWindow(w.hwnd, win32con.SW_SHOWMINNOACTIVE)
                break
    return "opened"


# ───────────────────────────── the server ─────────────────────────────


class _EmbeddedServer(uvicorn.Server):
    @contextlib.contextmanager
    def capture_signals(self):  # leave Ctrl+C to Buddy
        yield


class Dashboard:
    def __init__(
        self, cfg: dict, *, data_dir: Path, worker, memory, name: str, info: dict | None = None
    ):
        self.host = "127.0.0.1"
        self.port = int(cfg.get("port", 8765))
        self.mode = cfg.get("window", "app")  # app | tab | none
        self.worker, self.memory, self.name, self.info = worker, memory, name, info or {}
        self.observer: DashboardObserver | None = None
        self.note = lambda text: (
            None
        )  # set by the app: tells the voice brain what was done from the page
        self.dir = data_dir / "dashboard"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.token = self._token()
        self._history_file = self.dir / "history.jsonl"
        self.history = load_history(self._history_file)
        self.app = self._build()
        self._server: _EmbeddedServer | None = None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/?t={self.token}"

    def _token(self) -> str:
        f = self.dir / "token"
        if f.exists() and len(t := f.read_text("utf-8").strip()) >= 32:
            return t
        f.write_text(t := secrets.token_urlsafe(32), "utf-8")
        return t

    # ── auth ──
    def _authed(self, request: Request | WebSocket) -> bool:
        host = request.headers.get("host", "")
        if host not in (f"127.0.0.1:{self.port}", f"localhost:{self.port}"):
            return False
        origin = request.headers.get("origin")
        if origin and origin not in (
            f"http://127.0.0.1:{self.port}",
            f"http://localhost:{self.port}",
        ):
            return False
        return hmac.compare_digest(request.cookies.get(COOKIE, ""), self.token)

    def _guard(self, request: Request, *, write: bool = False) -> None:
        if not self._authed(request):
            raise HTTPException(401, "Open the dashboard from the link Buddy printed.")
        if write and request.headers.get("x-buddy") != "1":
            raise HTTPException(403, "Missing header.")

    # ── data ──
    def task_rows(self) -> list[dict]:
        rows = []
        for t in list(self.worker.tasks.values()):
            s = t.summary()
            s["cwd"] = t.cwd
            s["cost_usd"] = t.cost_usd
            s["instructions"] = t.instructions[:300]
            rows.append(s)
        return rows

    def snapshot(self) -> dict:
        obs = self.observer
        return {
            "name": self.name,
            "state": obs.state if obs else "idle",
            "info": self.info,
            "events": bus.history(),
            "tasks": self.task_rows(),
            "facts": self.facts(),
            "insights": insights(self.history),
        }

    def facts(self) -> list[str]:
        if not self.memory:
            return []
        return [line[2:] for line in self.memory.profile().splitlines() if line.startswith("- ")]

    def _build(self) -> FastAPI:
        app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

        @app.get("/", response_class=HTMLResponse)
        async def index(request: Request, t: str = ""):
            host_ok = request.headers.get("host", "") in (
                f"127.0.0.1:{self.port}",
                f"localhost:{self.port}",
            )
            if host_ok and t and hmac.compare_digest(t, self.token):
                from fastapi.responses import RedirectResponse

                r = RedirectResponse("/", status_code=303)
                r.set_cookie(
                    COOKIE, self.token, httponly=True, samesite="strict", max_age=86400 * 365
                )
                return r
            if not self._authed(request):
                return HTMLResponse(
                    "<body style='font:16px system-ui;background:#111;color:#ddd;padding:3em'>"
                    "Open the dashboard with the link Buddy prints when it starts, or say "
                    "&ldquo;Hey Buddy, open the dashboard&rdquo;.",
                    status_code=401,
                )
            return HTMLResponse(PAGE.read_text("utf-8"), headers={"Cache-Control": "no-store"})

        @app.get("/api/insights")
        async def api_insights(request: Request, days: int = 7):
            self._guard(request)
            return insights(self.history, max(1, min(days, KEEP_DAYS)))

        @app.get("/api/search")
        async def api_search(request: Request, q: str = ""):
            self._guard(request)
            q = q.strip()[:200]
            if not q:
                return {"memories": [], "tasks": [], "facts": []}
            low = q.lower()
            memories = []
            if self.memory:
                with contextlib.suppress(Exception):
                    memories = await asyncio.to_thread(self.memory.recall, q, 8)
            tasks = [
                r
                for r in self.task_rows()
                if low in r["instructions"].lower() or low in (r.get("result") or "").lower()
            ]
            return {
                "memories": memories,
                "tasks": tasks[:10],
                "facts": [f for f in self.facts() if low in f.lower()],
            }

        @app.post("/api/tasks/{task_id}/{action}")
        async def api_task(request: Request, task_id: int, action: str):
            self._guard(request, write=True)
            if action in ("approve", "deny"):
                ok = self.worker.answer_approval(task_id, action == "approve")
                if ok:
                    verb = "approved" if action == "approve" else "denied"
                    self.note(f"The user {verb} task {task_id}'s request from the dashboard.")
                    bus.emit(
                        "task",
                        id=task_id,
                        status="running",
                        doing=f"you {action}d it on the dashboard",
                    )
            elif action == "cancel":
                ok = await self.worker.cancel(task_id)
                if ok:
                    self.note(f"The user cancelled task {task_id} from the dashboard.")
            else:
                raise HTTPException(404, "Unknown action.")
            return JSONResponse({"ok": ok})

        @app.websocket("/ws")
        async def ws(sock: WebSocket):
            if not self._authed(sock):
                await sock.close(code=4401)
                return
            await sock.accept()
            q = bus.subscribe(2000)
            recv = asyncio.create_task(sock.receive())  # completes when the page closes
            get = asyncio.create_task(q.get())
            try:
                await sock.send_json({"type": "snapshot", **self.snapshot()})
                while True:
                    done, _ = await asyncio.wait(
                        {recv, get}, timeout=10, return_when=asyncio.FIRST_COMPLETED
                    )
                    if recv in done:
                        if recv.result()["type"] == "websocket.disconnect":
                            return
                        recv = asyncio.create_task(sock.receive())
                    if get in done:
                        await sock.send_json({"type": "event", "event": get.result()})
                        get = asyncio.create_task(q.get())
                    elif not done:
                        if not bus.is_subscribed(
                            q
                        ):  # fell behind and was dropped: make the page reconnect
                            await sock.close(code=4000)
                            return
                        await sock.send_json({"type": "ping"})
            except (WebSocketDisconnect, RuntimeError):
                pass
            finally:
                recv.cancel()
                get.cancel()
                bus.unsubscribe(q)

        return app

    # ── the window ──
    def open_window(self, *, minimized: bool = False, foreground: bool = True) -> str:
        if self.mode == "tab":
            webbrowser.open(self.url)
            return "tab"
        return show_window(self.url, self.name, minimized=minimized, foreground=foreground)

    async def open_window_when_ready(self, *, minimized: bool) -> None:
        """Wait for the server to listen, then show the window (without taking focus if minimized)."""
        for _ in range(150):
            if self._server is not None and self._server.started:
                break
            await asyncio.sleep(0.1)
        else:
            return
        try:
            how = await asyncio.to_thread(
                self.open_window, minimized=minimized, foreground=not minimized
            )
            logger.info(
                f"Dashboard window: {how}"
                + (" (minimized: restore it from the taskbar)" if minimized else "")
            )
        except Exception as e:
            logger.warning(
                f"Could not open the dashboard window ({type(e).__name__}: {e}); use the link above"
            )

    # ── running ──
    async def _record(self) -> None:
        """Append numbers-only events to the history file, so Insights survive restarts."""
        q = bus.subscribe(5000)
        try:
            with self._history_file.open("a", encoding="utf-8") as f:
                while True:
                    clean = persistable(await q.get())
                    if clean:
                        self.history.append(clean)
                        f.write(json.dumps(clean) + "\n")
                        f.flush()
        finally:
            bus.unsubscribe(q)

    async def serve(self) -> None:
        """Run until cancelled. Tries the next few ports if yours is taken."""
        recorder = asyncio.create_task(self._record())
        try:
            for port in range(self.port, self.port + 10):
                self.port = port
                self._server = _EmbeddedServer(
                    uvicorn.Config(
                        self.app,
                        host=self.host,
                        port=port,
                        log_level="warning",
                        ws="websockets-sansio",
                    )
                )
                try:
                    logger.info(f"Dashboard: {self.url}")
                    await self._server.serve()
                    return
                except SystemExit:  # uvicorn exits when it can't bind
                    logger.warning(f"Dashboard port {port} is busy; trying the next one")
        finally:
            recorder.cancel()
