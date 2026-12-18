"""Buddy's eyes and hands on Windows: look at the screen, click, type, move windows, open any app.

Plain Windows APIs only (ctypes + pywin32 + Pillow, all already installed): no new packages, and no
network except play_video's single YouTube search. Every action is also put on the event bus so the
dashboard can show what Buddy just did.

Coordinates: look_at_screen scales the screenshot down (cheaper for the model). The pointer then works in
the pixels of that last screenshot, and this module maps them back to the real screen.
"""

from __future__ import annotations

import base64
import contextlib
import ctypes
import difflib
import io
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

import psutil
import win32api
import win32con
import win32gui
import win32process
from loguru import logger
from PIL import Image, ImageGrab

from buddy.voice.events import bus

user32 = ctypes.windll.user32


class DesktopError(Exception):
    """Something Buddy can say out loud: 'there is no second monitor', 'look at the screen first'."""

    spoken = True  # the fast-path reads this attribute, so it needn't import this module


# ───────────────────────────── keyboard ─────────────────────────────

VK = {
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "insert": 0x2D,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12,
    "win": 0x5B, "windows": 0x5B, "cmd": 0x5B,
    "playpause": 0xB3, "nexttrack": 0xB0, "prevtrack": 0xB1,
    "volumeup": 0xAF, "volumedown": 0xAE, "mute": 0xAD,
}  # fmt: skip
EXTENDED = {
    0x26,
    0x28,
    0x25,
    0x27,
    0x24,
    0x23,
    0x21,
    0x22,
    0x2D,
    0x2E,
    0x5B,
    0xB3,
    0xB0,
    0xB1,
    0xAF,
    0xAE,
    0xAD,
}

KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x1, 0x2, 0x4
MOUSE_FLAGS = {  # button -> (down, up)
    "left": (0x2, 0x4),
    "right": (0x8, 0x10),
    "middle": (0x20, 0x40),
}


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t),
    ]  # fmt: skip


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t),
    ]  # fmt: skip


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


def _send(*events: _INPUT) -> None:
    arr = (_INPUT * len(events))(*events)
    if user32.SendInput(len(events), arr, ctypes.sizeof(_INPUT)) != len(events):
        raise DesktopError(
            "Windows refused the keyboard or mouse input (is a secure window in front?)."
        )


def _key_event(vk: int = 0, scan: int = 0, flags: int = 0) -> _INPUT:
    return _INPUT(1, _INPUTUNION(ki=_KEYBDINPUT(vk, scan, flags, 0, 0)))


def _mouse_event(flags: int, data: int = 0) -> _INPUT:
    return _INPUT(0, _INPUTUNION(mi=_MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0)))


def vk_for(token: str) -> int:
    t = token.strip().lower()
    if t in VK:
        return VK[t]
    if (m := re.fullmatch(r"f(\d{1,2})", t)) and 1 <= int(m[1]) <= 24:
        return 0x6F + int(m[1])
    if len(t) == 1:
        if t.isalnum() and t.isascii():
            return ord(t.upper())
        code = user32.VkKeyScanW(ord(t)) & 0xFF
        if code != 0xFF:
            return code
    raise DesktopError(f"I don't know the key '{token}'.")


def parse_keys(spec: str) -> list[list[int]]:
    """'ctrl+l enter' -> [[CTRL, L], [ENTER]]: space-separated presses, '+' joins keys held together."""
    combos = [[vk_for(k) for k in c.split("+") if k] for c in spec.split() if c]
    if not combos:
        raise DesktopError("No keys to press.")
    return combos


def press(combo: list[int]) -> None:
    def flag(vk: int, up: bool = False) -> int:
        return (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED else 0) | (KEYEVENTF_KEYUP if up else 0)

    _send(*[_key_event(vk, 0, flag(vk)) for vk in combo])
    _send(*[_key_event(vk, 0, flag(vk, True)) for vk in reversed(combo)])


def type_text(text: str) -> None:
    """Types real characters (any language, emoji) into whatever has focus."""
    for ch in text:
        if ch == "\n":
            press([VK["enter"]])
        elif ch == "\t":
            press([VK["tab"]])
        else:
            units = ch.encode("utf-16-le")
            for i in range(0, len(units), 2):
                code = int.from_bytes(units[i : i + 2], "little")
                _send(
                    _key_event(0, code, KEYEVENTF_UNICODE),
                    _key_event(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP),
                )
        time.sleep(0.004)


# ───────────────────────────── monitors and windows ─────────────────────────────


@dataclass
class Monitor:
    n: int  # 1 = leftmost
    hmon: int
    left: int
    top: int
    right: int
    bottom: int
    work: tuple[int, int, int, int]  # minus the taskbar
    primary: bool

    @property
    def label(self) -> str:
        return f"monitor {self.n}" + (" (primary)" if self.primary else "")


def monitors() -> list[Monitor]:
    found = []
    for hmon, _dc, _rect in win32api.EnumDisplayMonitors():
        info = win32api.GetMonitorInfo(hmon)
        x0, t, r, b = info["Monitor"]
        found.append((x0, t, r, b, info["Work"], bool(info["Flags"] & 1), int(hmon)))
    found.sort(key=lambda m: (m[0], m[1]))
    return [Monitor(i + 1, h, x0, t, r, b, w, p) for i, (x0, t, r, b, w, p, h) in enumerate(found)]


_ORDINALS = {
    "first": 1, "one": 1, "second": 2, "two": 2, "third": 3, "three": 3, "fourth": 4, "four": 4,
}  # fmt: skip


def pick_monitor(spec: str | int | None, ms: list[Monitor], current: int | None = None) -> Monitor:
    """'second', '2', 'left', 'right', 'primary', 'other' (the next one over) -> a Monitor."""
    s = str(spec or "").lower().strip()
    s = re.sub(r"^(?:my |the )+|(?: monitor| screen| display)$", "", s).strip()
    if not s:
        raise DesktopError("Which monitor?")
    if s in ("primary", "main", "laptop", "built-in", "builtin"):
        return next((m for m in ms if m.primary), ms[0])
    if s in ("left", "leftmost"):
        return ms[0]
    if s in ("right", "rightmost"):
        return ms[-1]
    if s in ("other", "another", "next", "opposite", "external"):
        if len(ms) < 2:
            raise DesktopError("There's only one monitor.")
        cur = current or 1
        return (
            ms[cur % len(ms)] if s != "external" else next((m for m in ms if not m.primary), ms[-1])
        )
    n = int(s) if s.isdigit() else _ORDINALS.get(s)
    if n and n <= len(ms):
        return ms[n - 1]
    if n:
        raise DesktopError(f"There are only {len(ms)} monitor{'s' if len(ms) != 1 else ''}.")
    raise DesktopError(f"I don't know which monitor '{spec}' is.")


@dataclass
class Window:
    hwnd: int
    title: str
    app: str  # process name without .exe
    monitor: int
    state: str  # normal / maximized / minimized

    def brief(self) -> str:
        return f"{self.app}: {self.title[:70]} (monitor {self.monitor}, {self.state})"


def _cloaked(hwnd: int) -> bool:
    v = wintypes.DWORD(0)
    ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(v), 4)
    return bool(v.value)


def _describe(hwnd: int, ms: list[Monitor]) -> Window:
    try:
        pid = win32process.GetWindowThreadProcessId(hwnd)[1]
        app = psutil.Process(pid).name().lower().removesuffix(".exe")
    except Exception:
        app = "?"
    hmon = int(win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST))
    mon = next((m.n for m in ms if m.hmon == hmon), 1)
    state = (
        "minimized"
        if win32gui.IsIconic(hwnd)
        else "maximized"
        if user32.IsZoomed(hwnd)
        else "normal"
    )
    return Window(hwnd, win32gui.GetWindowText(hwnd), app, mon, state)


def list_windows() -> list[Window]:
    ms, found = monitors(), []

    def visit(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or _cloaked(hwnd):
            return
        title = win32gui.GetWindowText(hwnd)
        if not title or title == "Program Manager":
            return
        if win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW:
            return
        found.append(_describe(hwnd, ms))

    win32gui.EnumWindows(visit, None)
    return found  # top of the stack first


def find_window(spec: str = "") -> Window:
    """A window by part of its title or its app name ('chrome'); empty = the one in front."""
    ms = monitors()
    s = spec.lower().strip()
    if not s or s in ("this", "that", "current", "active", "this window", "the current window"):
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            raise DesktopError("No window is in front right now.")
        return _describe(hwnd, ms)
    best, best_score = None, 0.0
    for w in list_windows():
        title, app = w.title.lower(), w.app
        score = 3.0 if s == app else 2.5 if s in app or app in s else 2.0 if s in title else 0.0
        if not score:
            score = difflib.SequenceMatcher(None, s, title[: len(s) + 8]).ratio() - 0.3
        if score > best_score:
            best, best_score = w, score
    if not best or best_score < 0.5:
        raise DesktopError(f"I can't find a window called {spec}.")
    return best


def focus(hwnd: int) -> None:
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    # Windows only lets the foreground app change focus. Sharing the front app's input queue for a
    # moment lifts that block (no fake Alt key: that would open menus in the app you're using).
    front = win32gui.GetForegroundWindow()
    mine = win32api.GetCurrentThreadId()
    theirs = win32process.GetWindowThreadProcessId(front)[0] if front else mine
    attached = theirs != mine and user32.AttachThreadInput(mine, theirs, True)
    try:
        win32gui.BringWindowToTop(hwnd)
        win32gui.SetForegroundWindow(hwnd)
    except Exception as e:
        raise DesktopError("Windows wouldn't bring that window to the front.") from e
    finally:
        if attached:
            user32.AttachThreadInput(mine, theirs, False)


def move_window(w: Window, target: Monitor, ms: list[Monitor]) -> None:
    src = next((m for m in ms if m.n == w.monitor), ms[0])
    maximized = w.state == "maximized"
    if w.state != "normal":
        win32gui.ShowWindow(w.hwnd, win32con.SW_RESTORE)
    x0, t, r, b = win32gui.GetWindowRect(w.hwnd)
    tl, tt, tr, tb = target.work
    ww, wh = min(r - x0, tr - tl), min(b - t, tb - tt)
    x = tl + min(max(x0 - src.work[0], 0), (tr - tl) - ww)
    y = tt + min(max(t - src.work[1], 0), (tb - tt) - wh)
    win32gui.SetWindowPos(w.hwnd, 0, x, y, ww, wh, win32con.SWP_NOZORDER | win32con.SWP_SHOWWINDOW)
    if maximized:
        win32gui.ShowWindow(w.hwnd, win32con.SW_MAXIMIZE)


def snap_window(w: Window, side: str, ms: list[Monitor]) -> None:
    m = next((m for m in ms if m.n == w.monitor), ms[0])
    x0, t, r, b = m.work
    half = (r - x0) // 2
    if w.state != "normal":
        win32gui.ShowWindow(w.hwnd, win32con.SW_RESTORE)
    x = x0 if side == "left" else x0 + half
    win32gui.SetWindowPos(
        w.hwnd, 0, x, t, half, b - t, win32con.SWP_NOZORDER | win32con.SWP_SHOWWINDOW
    )


# ───────────────────────────── launching apps ─────────────────────────────

BUILTIN_APPS: dict[str, list[str]] = {
    "terminal": ["wt.exe", "powershell.exe"],
    "windows terminal": ["wt.exe"],
    "powershell": ["powershell.exe"],
    "command prompt": ["cmd.exe"],
    "cmd": ["cmd.exe"],
    "task manager": ["taskmgr.exe"],
    "paint": ["mspaint.exe"],
    "snipping tool": ["snippingtool.exe"],
    "control panel": ["control.exe"],
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "file explorer": ["explorer.exe"],
    "explorer": ["explorer.exe"],
}
_CONSOLES = {"powershell.exe", "cmd.exe"}
_SETTINGS = {
    "settings": "ms-settings:",
    "windows settings": "ms-settings:",
    "bluetooth settings": "ms-settings:bluetooth",
}


def norm(name: str) -> str:
    n = re.sub(r"\s+", " ", re.sub(r"[^\w\s+#.-]", " ", name.lower())).strip()
    n = re.sub(r"^(?:the |my |a )+", "", n)
    return re.sub(r"\s+(?:app|application|program|software)$", "", n)


def best_match(spoken: str, names: list[str]) -> str | None:
    """Strict on purpose: opening the wrong app is worse than saying 'I can't find it'."""
    s = norm(spoken)
    if not s:
        return None
    if s in names:
        return s
    tokens = set(s.split())
    ranked = sorted(names, key=len)
    for n in ranked:
        if n.startswith(s + " "):
            return n
    for n in ranked:
        if len(s) >= 4 and tokens <= set(n.split()):
            return n
    close = difflib.get_close_matches(s, names, n=1, cutoff=0.86)
    return close[0] if close else None


class Desktop:
    def __init__(self, cfg: dict | None = None, apps: dict[str, str] | None = None):
        cfg = cfg or {}
        self.apps = {k.lower(): v for k, v in (apps or {}).items()}
        self.width = int(cfg.get("screenshot_width", 1280))
        self.quality = int(cfg.get("jpeg_quality", 70))
        self.allow_input = bool(cfg.get("allow_input", True))
        self._view: tuple[int, int, float] | None = (
            None  # (left, top, scale) of the last screenshot
        )
        self._shortcuts: dict[str, Path] | None = None
        self._uwp: dict[str, str] | None = None
        self._index_lock = threading.Lock()
        try:  # so coordinates are real pixels on a scaled (125%/150%) display
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            with contextlib.suppress(Exception):
                user32.SetProcessDPIAware()

    # ── seeing ──
    def _grab(self, bbox: tuple[int, int, int, int]) -> Image.Image:
        return ImageGrab.grab(bbox=bbox, all_screens=True)

    def screenshot(self, monitor: str | int | None = None) -> dict:
        ms = monitors()
        if monitor:
            m = pick_monitor(monitor, ms)
        else:  # the monitor you're working on = the one with the window in front
            fg = win32gui.GetForegroundWindow()
            m = next((x for x in ms if fg and x.n == _describe(fg, ms).monitor), ms[0])
        img = self._grab((m.left, m.top, m.right, m.bottom))
        scale = min(1.0, self.width / img.width)
        if scale < 1:
            img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=self.quality)
        self._view = (m.left, m.top, scale)
        bus.emit("desktop", action="look", detail=m.label)
        return {
            "data": base64.b64encode(buf.getvalue()).decode(),
            "mime": "image/jpeg",
            "width": img.width,
            "height": img.height,
            "monitor": m.n,
            "monitors": len(ms),
            "bytes": buf.tell(),
        }

    # ── doing ──
    def _need_input(self) -> None:
        if not self.allow_input:
            raise DesktopError("Clicking and typing are turned off in voice.toml.")

    def _to_screen(self, x: int, y: int) -> tuple[int, int]:
        if self._view is None:
            raise DesktopError("I need to look at the screen first.")
        left, top, scale = self._view
        return round(left + x / scale), round(top + y / scale)

    def pointer(
        self, action: str, x: int | None = None, y: int | None = None, amount: int = 3
    ) -> str:
        self._need_input()
        if action == "scroll":
            if x is not None and y is not None:
                user32.SetCursorPos(*self._to_screen(x, y))
            _send(_mouse_event(0x800, -120 * amount))  # positive amount scrolls down
        else:
            if x is None or y is None:
                raise DesktopError("Where should I click?")
            px, py = self._to_screen(x, y)
            vl, vt = win32api.GetSystemMetrics(76), win32api.GetSystemMetrics(77)
            vw, vh = win32api.GetSystemMetrics(78), win32api.GetSystemMetrics(79)
            if not (vl <= px < vl + vw and vt <= py < vt + vh):
                raise DesktopError("That point is off the screen.")
            user32.SetCursorPos(px, py)
            if action != "move":
                down, up = MOUSE_FLAGS["right" if action == "right_click" else "left"]
                for _ in range(2 if action == "double_click" else 1):
                    _send(_mouse_event(down), _mouse_event(up))
                    time.sleep(0.05)
        bus.emit("desktop", action=action, detail=f"{x},{y}" if x is not None else "")
        time.sleep(0.15)
        return "done"

    def keyboard(self, text: str = "", keys: str = "", repeat: int = 1) -> str:
        self._need_input()
        if text:
            type_text(text)
            bus.emit("desktop", action="type", detail=f"{len(text)} characters")
        if keys:
            combos = parse_keys(keys)
            for _ in range(max(1, min(repeat, 50))):
                for c in combos:
                    press(c)
                    time.sleep(0.03)
            bus.emit("desktop", action="keys", detail=keys)
        if not (text or keys):
            raise DesktopError("Nothing to type or press.")
        time.sleep(0.1)
        return "done"

    def window(self, action: str, title: str = "", monitor: str = "") -> object:
        ms = monitors()
        if action == "list":
            return [w.brief() for w in list_windows()[:15]] + [
                f"{len(ms)} monitor(s), numbered left to right"
            ]
        w = find_window(title)
        if action == "focus":
            focus(w.hwnd)
        elif action == "move":
            target = pick_monitor(monitor, ms, current=w.monitor)
            if (
                target.n == w.monitor
                and len(ms) > 1
                and str(monitor).lower().strip() in ("other", "next")
            ):
                raise DesktopError("It's already there.")
            move_window(w, target, ms)
            bus.emit("desktop", action="move", detail=f"{w.app} → {target.label}")
            return f"moved {w.app} to {target.label}"
        elif action in ("maximize", "minimize", "restore"):
            flag = {
                "maximize": win32con.SW_MAXIMIZE,
                "minimize": win32con.SW_MINIMIZE,
                "restore": win32con.SW_RESTORE,
            }
            win32gui.ShowWindow(w.hwnd, flag[action])
        elif action in ("snap_left", "snap_right"):
            snap_window(w, action.removeprefix("snap_"), ms)
        else:
            raise DesktopError(f"I can't {action} a window.")
        bus.emit("desktop", action=action, detail=w.app)
        return f"{action} {w.app}"

    def media(self, key: str, times: int = 1) -> None:
        for _ in range(max(1, min(times, 20))):
            press([VK[key]])
            time.sleep(0.02)
        bus.emit("desktop", action="media", detail=key)

    # ── opening ──
    def _index(self) -> None:
        with self._index_lock:
            if self._shortcuts is not None:
                return
            found: dict[str, Path] = {}
            roots = [
                Path(os.environ.get("PROGRAMDATA", "C:/ProgramData"))
                / "Microsoft/Windows/Start Menu/Programs",
                Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
            ]
            for root in roots:
                for p in root.rglob("*.lnk") if root.exists() else []:
                    if "uninstall" not in p.stem.lower():
                        found.setdefault(norm(p.stem), p)
            self._shortcuts = found
            uwp: dict[str, str] = {}
            try:  # apps from the Microsoft Store (Spotify, WhatsApp, Photos...)
                out = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-Command", "Get-StartApps | ForEach-Object { $_.Name + '|' + $_.AppID }"],  # noqa: S607
                    capture_output=True, text=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW,
                ).stdout  # fmt: skip
                for line in out.splitlines():
                    name, _, appid = line.rpartition("|")
                    if name and appid:
                        uwp.setdefault(norm(name), appid.strip())
            except Exception as e:
                logger.warning(f"Could not list Store apps: {e}")
            self._uwp = uwp
            logger.info(
                f"Desktop: {len(found)} Start Menu shortcuts, {len(uwp)} Store apps indexed"
            )

    def warm(self) -> None:
        threading.Thread(target=self._index, daemon=True, name="desktop-index").start()

    def launch(self, name: str) -> str | None:
        """Opens an app by spoken name. Returns what it opened, or None if nothing matched closely."""
        n = norm(name)
        if not n:
            return None
        if n in self.apps:  # your own voice.toml [apps]: runs exactly what you wrote there
            subprocess.Popen(self.apps[n], shell=True)  # noqa: S602
            return n
        if n in _SETTINGS:
            os.startfile(_SETTINGS[n])  # noqa: S606
            return n
        if n in BUILTIN_APPS:
            for exe in BUILTIN_APPS[n]:
                if shutil.which(exe):
                    flags = subprocess.CREATE_NEW_CONSOLE if exe in _CONSOLES else 0
                    subprocess.Popen([exe], creationflags=flags)  # noqa: S603
                    return n
        self._index()
        assert self._shortcuts is not None
        assert self._uwp is not None
        if (hit := best_match(n, list(self._shortcuts))) is not None:
            os.startfile(self._shortcuts[hit])  # noqa: S606
            return hit
        if (hit := best_match(n, list(self._uwp))) is not None:
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{self._uwp[hit]}"])  # noqa: S603, S607
            return hit
        if re.fullmatch(r"[\w.-]+", n) and (exe := shutil.which(n)):
            subprocess.Popen([exe])  # noqa: S603
            return n
        return None

    def open(self, target: str) -> str | None:
        """A web address or an app name, whichever it is."""
        t = target.strip()
        if re.match(r"^(https?://)?[\w-]+(\.[\w-]+)+(/\S*)?$", t) and norm(t) not in self.apps:
            webbrowser.open(t if t.startswith("http") else f"https://{t}")
            return t
        opened = self.launch(t)
        if opened:
            bus.emit("desktop", action="open", detail=opened)
        return opened

    def play_video(self, query: str) -> dict:
        """Finds the top YouTube result for what you asked and opens it in your browser."""
        url = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": query})
        req = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"}
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as r:  # noqa: S310
                html = r.read().decode("utf-8", "ignore")
        except Exception as e:
            raise DesktopError("I couldn't reach YouTube.") from e
        hit = parse_youtube_results(html)
        if not hit:
            raise DesktopError("I couldn't find a video for that.")
        webbrowser.open(f"https://www.youtube.com/watch?v={hit['id']}")
        bus.emit("desktop", action="play", detail=hit["title"])
        return hit


def parse_youtube_results(html: str) -> dict | None:
    m = re.search(
        r'"videoRenderer":\{"videoId":"([\w-]{11})".{0,2500}?"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"',
        html,
        re.S,
    )
    if not m:
        m2 = re.search(r'"videoId":"([\w-]{11})"', html)
        return {"id": m2[1], "title": ""} if m2 else None
    try:
        title = json.loads(f'"{m[2]}"')
    except ValueError:
        title = m[2]
    return {"id": m[1], "title": title}
