"""Buddy's face: a full-screen ASCII-art terminal UI.

An observer watches the pipeline and keeps a small picture of what's going on;
Rich redraws it ~12 times a second:

    sleeping   eyes shut, z's float up          (say "Hey Buddy")
    listening  eyes open, blinks now and then
    hearing    eyes wide, ears light up with your mic level
    thinking   eyes dart around, thought bubble
    talking    mouth moves, sound waves
    working    antenna blinks while Claude Code tasks run

Keys: space = stop talking, q = quit.
"""

from __future__ import annotations

import math
import random
import time
from collections import deque

import numpy as np
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    InputAudioRawFrame,
    InterruptionFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
    TranscriptionFrame,
    TTSSpeakFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.observers.base_observer import BaseObserver, FramePushed
from rich.console import Group
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

TITLE = [
    " ___ _   _ ___  ___ __   __",
    "| _ ) | | |   \\|   \\\\ \\ / /",
    "| _ \\ |_| | |) | |) |\\ V / ",
    "|___/\\___/|___/|___/  |_|  ",
]

EYES = {  # 9 characters each
    "open": "(o)   (o)",
    "wide": "(O)   (O)",
    "blink": "(-)   (-)",
    "shut": " -     - ",
    "left": "(o ) (o )",
    "right": "( o) ( o)",
    "up": "(^)   (^)",
}
MOUTHS = {  # 5 characters each
    "rest": " ___ ",
    "smile": "\\___/",
    "o": " (_) ",
    "small": " \\_/ ",
    "open": "(   )",
    "flat": " --- ",
    "sleep": " ~~~ ",
}
STATE_STYLE = {
    "sleeping": ("steel_blue", "zzz... say “Hey {name}”"),
    "listening": ("green3", "listening"),
    "hearing": ("bright_green", "hearing you"),
    "thinking": ("gold1", "thinking"),
    "talking": ("deep_sky_blue1", "talking  ·  space to stop"),
}
TASK_ICON = {"running": "◐◓◑◒", "needs_approval": "?", "done": "✓", "failed": "✗", "cancelled": "■"}
TASK_STYLE = {
    "running": "magenta",
    "needs_approval": "yellow",
    "done": "green",
    "failed": "red",
    "cancelled": "grey50",
}


class BuddyUI(BaseObserver):
    def __init__(self, name: str, worker, mic_source, awake_fn, **kwargs):
        super().__init__(**kwargs)
        self.buddy_name = name
        self.worker = worker
        self.mic_source = mic_source  # the transport input processor: real mic audio comes from it
        self.awake_fn = awake_fn  # () -> bool: is Buddy listening for commands right now?
        self.user_speaking = self.bot_speaking = self.thinking = False
        self.mic_level = 0.0
        self.log: deque[tuple[str, str]] = deque(maxlen=40)
        self._reply = ""
        self._seen: deque[int] = deque(maxlen=512)
        self.latency_total: float | None = None
        self.latency_parts: list[str] = []
        self.status_note = "starting up…"
        self._blink_until = 0.0
        self._next_blink = time.monotonic() + 3

    # ---- fed by the pipeline ------------------------------------------------------------

    async def on_push_frame(self, data: FramePushed):
        f = data.frame
        if isinstance(f, InputAudioRawFrame):
            if data.source is self.mic_source:
                pcm = np.frombuffer(f.audio, dtype=np.int16).astype(np.float32)
                rms = float(np.sqrt(np.mean(pcm * pcm))) if pcm.size else 0.0
                level = min(
                    1.0, max(0.0, (20 * math.log10(rms + 1e-6) - 30) / 45)
                )  # ~30-75 dB -> 0..1
                self.mic_level = max(level, self.mic_level * 0.8)
            return
        if f.id in self._seen:  # frames are reported at every hop; handle each once
            return
        self._seen.append(f.id)
        if isinstance(f, UserStartedSpeakingFrame):
            self.user_speaking = True
        elif isinstance(f, UserStoppedSpeakingFrame):
            self.user_speaking = False
        elif isinstance(f, BotStartedSpeakingFrame):
            self.bot_speaking = True
        elif isinstance(f, BotStoppedSpeakingFrame):
            self.bot_speaking = False
        elif isinstance(f, LLMFullResponseStartFrame):
            self.thinking, self._reply = True, ""
        elif isinstance(f, LLMTextFrame):
            self.thinking = False
            self._reply += f.text
            self._set_reply()
        elif isinstance(f, (LLMFullResponseEndFrame, InterruptionFrame)):
            self.thinking = False
            self._reply = ""
        elif isinstance(f, TTSSpeakFrame):
            self.thinking = False
            self.log.append(("buddy", f.text))
        elif isinstance(f, TranscriptionFrame) and f.text.strip():
            self.log.append(("you" if self.awake_fn() else "ignored", f.text.strip()))

    def _set_reply(self):
        text = " ".join(self._reply.split())
        if self.log and self.log[-1][0] == "buddy*":
            self.log[-1] = ("buddy*", text)
        else:
            self.log.append(("buddy*", text))

    def _tasks(self) -> list:
        return list(self.worker.tasks.values()) if self.worker else []

    def task_note(self, text: str):
        self.log.append(("task", text))

    def latency(self, total: float | None = None, lines: list[str] | None = None):
        if total is not None:
            self.latency_total = total
        if lines is not None:
            # "0.310s  transcription   [MoonshineSTTService#0]" -> "hearing 0.31s"
            short = {
                "endpointing wait": "turn end",
                "transcription": "speech-to-text",
                "llm inference": "claude",
                "speech synthesis": "voice",
            }
            parts = []
            for line in lines:
                secs, _, label = line.split("[")[0].strip().partition(" ")
                label = label.strip().lower()
                if secs.endswith("s") and label and label != "total":
                    parts.append(f"{short.get(label, label)} {float(secs[:-1]):.2f}s")
            self.latency_parts = parts

    # ---- drawing ------------------------------------------------------------------------

    def state(self) -> str:
        if self.bot_speaking:
            return "talking"
        if self.thinking:
            return "thinking"
        if not self.awake_fn():
            return "sleeping"
        return "hearing" if self.user_speaking or self.mic_level > 0.35 else "listening"

    def __rich__(self):
        self.mic_level *= 0.85  # meters fall back between frames
        layout = Layout()
        layout.split_column(
            Layout(name="top", size=11),
            Layout(name="mid", ratio=1),
            Layout(name="bottom", size=3),
        )
        layout["mid"].split_row(Layout(name="chat", ratio=3), Layout(name="tasks", ratio=2))
        layout["top"].update(self._face_panel())
        layout["chat"].update(self._chat_panel())
        layout["tasks"].update(self._tasks_panel())
        layout["bottom"].update(self._footer())
        return layout

    def _face_panel(self):
        st = self.state()
        color, note = STATE_STYLE[st]
        t = time.monotonic()
        working = any(x.status in ("running", "needs_approval") for x in self._tasks())

        # eyes
        if st == "sleeping":
            eyes = EYES["shut"]
        elif st == "thinking":
            eyes = EYES[["left", "up", "right", "up"][int(t * 2.5) % 4]]
        elif st == "hearing":
            eyes = EYES["wide"]
        else:
            if t > self._next_blink:
                self._blink_until, self._next_blink = t + 0.15, t + random.uniform(2.5, 6)
            eyes = EYES["blink"] if t < self._blink_until else EYES["open"]

        # mouth
        if st == "talking":
            mouth = MOUTHS[random.choice(["small", "open", "o", "smile", "small", "open"])]
        elif st == "sleeping":
            mouth = MOUTHS["sleep"]
        elif st == "thinking":
            mouth = MOUTHS["flat"]
        elif st == "hearing":
            mouth = MOUTHS["o"]
        else:
            mouth = MOUTHS["smile"]

        antenna = ("*" if int(t * 4) % 2 else "o") if working else "o"
        ear = self._ears(st)
        side = self._side(st, t)

        # Every row is exactly 21 characters, so the head stays square when centred.
        head = [
            f"          {antenna}          ",
            "          |          ",
            "   .-------------.   ",
            "  /               \\  ",
            f"{ear[0][0]}|   {eyes}   |{ear[0][1]}",
            f"{ear[1][0]}|               |{ear[1][1]}",
            f"{ear[2][0]}|     {mouth}     |{ear[2][1]}",
            "  \\_______________/  ",
            "     |_|     |_|     ",
        ]
        art = Text(justify="left", no_wrap=True)
        for i, line in enumerate(head):
            art.append(line, style=color)
            art.append(f"{side[i]:<16}", style="bold " + color)  # fixed width keeps rows aligned
            if i < len(head) - 1:
                art.append("\n")

        title = Text("\n".join(TITLE), style="bold " + color, no_wrap=True)
        status = Text(note.format(name=self.buddy_name), style=color)
        if working:
            n = sum(x.status in ("running", "needs_approval") for x in self._tasks())
            status.append(f"\nClaude Code: {n} task{'s' if n > 1 else ''} running", style="magenta")
        if self.status_note:
            status.append(f"\n{self.status_note}", style="grey50")

        grid = Table.grid(expand=True)
        grid.add_column(justify="right", ratio=1)
        grid.add_column(justify="left", ratio=1)
        grid.add_row(art, Group(Text(""), title, Text(""), status))
        return Panel(grid, border_style=color, padding=(0, 2))

    def _ears(self, st: str) -> list[tuple[str, str]]:
        """Two little level meters on the sides of the head, driven by the mic."""
        if st not in ("hearing", "listening"):
            return [("  ", "  ")] * 3
        return [
            ("▐█", "█▌") if self.mic_level > threshold else (" ▕", "▏ ")
            for threshold in (0.66, 0.33, 0.05)  # top, middle, bottom
        ]

    def _side(self, st: str, t: float) -> list[str]:
        """Things floating to the right of the head: z's, thought bubble, sound waves."""
        side = [""] * 9
        if st == "sleeping":
            phase = int(t * 1.5) % 3
            for k, ch in enumerate("zZz"):
                row = 3 - k - phase + 2
                if 0 <= row < 9:
                    side[row] = "   " + " " * (k * 2) + ch
        elif st == "thinking":
            dots = "." * (int(t * 3) % 4)
            side[1], side[2], side[3] = (
                "      .-------.",
                f"   o  ( {dots:<3}   )",
                " o    '-------'",
            )
        elif st == "talking":
            waves = ["", " )", " ))", " )))"][random.randint(1, 3)]
            side[5], side[6] = waves, waves
        return side

    def _chat_panel(self):
        lines = Text()
        for who, text in list(self.log)[-14:]:
            if who == "you":
                lines.append("you    ", style="bold green")
                lines.append(text + "\n")
            elif who == "ignored":
                lines.append(
                    f"(heard, not for {self.buddy_name.lower()}) {text}\n", style="grey37 italic"
                )
            elif who.startswith("buddy"):
                lines.append(f"{self.buddy_name.lower():<7}", style="bold deep_sky_blue1")
                lines.append(text + "\n", style="deep_sky_blue1")
            elif who == "task":
                lines.append("task   ", style="bold magenta")
                lines.append(text + "\n", style="magenta")
        if not self.log:
            lines.append(f"Say “Hey {self.buddy_name}, …” and talk normally.\n", style="grey50")
            lines.append(f"e.g. “Hey {self.buddy_name}, open YouTube”\n", style="grey50")
            lines.append(
                f"     “Hey {self.buddy_name}, in BetterDev run the tests and tell me what fails”\n",
                style="grey50",
            )
        return Panel(lines, title="conversation", title_align="left", border_style="grey50")

    def _tasks_panel(self):
        tbl = Table.grid(padding=(0, 1))
        tbl.add_column(width=2)
        tbl.add_column()
        t = time.monotonic()
        tasks = self._tasks()[-8:]
        for task in reversed(tasks):
            icon = TASK_ICON.get(task.status, "·")
            if task.status == "running":
                icon = icon[int(t * 6) % 4]
            secs = round((task.finished or t) - task.started)
            style = TASK_STYLE.get(task.status, "white")
            head = Text(
                f"#{task.id} {task.status.replace('_', ' ')}  {secs}s", style="bold " + style
            )
            body = Text(
                _clip(
                    task.result if task.result and task.status != "running" else task.last_activity,
                    90,
                ),
                style="grey70",
            )
            tbl.add_row(Text(icon, style=style), Group(head, body))
        if not tasks:
            tbl.add_row(
                "",
                Text(
                    "No Claude Code tasks yet.\nAsk for real work and it runs here\nwhile you keep talking.",
                    style="grey50",
                ),
            )
        return Panel(
            tbl,
            title="claude code",
            title_align="left",
            border_style="magenta" if tasks else "grey50",
        )

    def _footer(self):
        txt = Text()
        if self.latency_total is not None:
            txt.append(f"last reply {self.latency_total:.2f}s", style="bold")
            if self.latency_parts:
                txt.append("  (" + " · ".join(self.latency_parts[:5]) + ")", style="grey62")
        else:
            txt.append("reply latency shows here after the first answer", style="grey50")
        txt.append("     space: stop talking  ·  q: quit", style="grey50")
        return Panel(txt, border_style="grey50")


def _clip(text: str | None, n: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"
