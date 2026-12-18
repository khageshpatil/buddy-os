"""Things you say that need no model: answered locally in milliseconds, for zero tokens.

Every pattern is anchored to the whole utterance, so "yes but also open youtube" or "what time is the
meeting" never match; they fall through to Claude. The rules are deliberately narrow: a wrong guess here
costs more than a Claude call does.

    yes / no to a pending approval     (only one approval pending; "okay" and "sure" are NOT a yes)
    cancel the task                    (only one task running)
    how's the task going / status
    what time is it / what's the date
    open notepad / open youtube.com    (your [apps], real domains, and any app in the Start Menu)
    pause / resume / next song / volume up / mute
    play <anything> on youtube
    move this window to the other monitor / maximize / snap left
    open the dashboard
    thanks, and a bare "Hey Buddy"
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

YES = {
    "yes", "yeah", "yep", "yup", "yes please", "yes do it", "yes go ahead", "yeah go ahead",
    "yeah do it", "go ahead", "do it", "please do", "go for it", "approve", "approved", "allow",
    "allow it", "you can", "yes you can",
}  # fmt: skip
NO = {
    "no", "nope", "no thanks", "no thank you", "don't", "do not", "don't do it", "don't do that",
    "no don't", "deny", "denied", "reject", "not now", "don't allow it", "no don't do it",
}  # fmt: skip
THANKS = {"thanks", "thank you", "thanks a lot", "thank you so much", "cheers", "thanks so much"}

_CANCEL = re.compile(
    r"^(?:please )?(?:cancel|abort|kill)(?: (?:the|that|this|my))?(?: (?:task|job|work|it|that))?(?: now)?$"
    r"|^(?:please )?stop (?:the|that|this|my) (?:task|job|work)(?: now)?$"
)
_STATUS = re.compile(
    r"^(?:what(?:'s| is)(?: the)? (?:status|progress)(?: of (?:the|that) (?:task|job))?"
    r"|(?:status|progress)(?: report| update)?"
    r"|how(?:'s| is| are) (?:the|that|my) (?:task|job|work|tasks)(?: going| doing| coming along)?"
    r"|(?:is|are) (?:the|that|my) (?:task|job|work|tasks) (?:done|finished|ready)(?: yet)?"
    r"|(?:any )?(?:news|updates?) (?:on|about) (?:the|that|my) (?:task|job|work)"
    r"|what are you working on(?: right now)?"
    r"|are you done(?: yet)?)$"
)
_TIME = re.compile(
    r"^(?:what(?:'s| is)(?: the)? time(?: is it)?(?: now| right now)?"
    r"|what time is it(?: now| right now)?"
    r"|tell me the time|do you have the time|current time)$"
)
_DATE = re.compile(
    r"^(?:what(?:'s| is)(?: the)? (?:date|day)(?: is it)?(?: today)?"
    r"|what day is it(?: today)?|what(?:'s| is) today(?:'s date)?"
    r"|what(?:'s| is) the date today|today's date|tell me the date)$"
)
_OPEN = re.compile(r"^(?:please )?(?:open|launch|start)(?: up)? (?:the )?(.+)$")
_DASHBOARD = re.compile(
    r"^(?:please )?(?:open|show|launch|bring up|pull up)(?: me)?(?: the| your| buddy s| my)? "
    r"(?:buddy )?(?:dashboard|control panel|ui|activity view)(?: page)?$"
)
_NOT_APPS = {"it", "that", "this", "them", "up", "one", "everything", "something", "a", "my"}

# What follows only runs when the desktop module is on.
_PLAY_YT = re.compile(
    r"^(?:please )?(?:play|put on|watch)(?: me)?(?: some)? (.+?) (?:on|in|from) youtube$"
)
_MEDIA_OBJ = r"(?: (?:it|this|that|the (?:video|music|song|media|playback|track)))?"
_PAUSE = re.compile(rf"^(?:please )?pause{_MEDIA_OBJ}$")
_RESUME = re.compile(rf"^(?:please )?(?:resume|unpause|continue playing|play){_MEDIA_OBJ}$")
_NEXT = re.compile(
    r"^(?:please )?(?:next (?:song|track|video)|skip(?: (?:this|the|that))?(?: (?:song|track|video))?)$"
)
_PREV = re.compile(r"^(?:please )?(?:previous|last|go back a) (?:song|track|video)$")
_VOL_UP = re.compile(
    r"^(?:please )?(?:volume up|turn (?:it|the volume) up|louder|raise the volume)$"
)
_VOL_DOWN = re.compile(
    r"^(?:please )?(?:volume down|turn (?:it|the volume) down|quieter|lower the volume)$"
)
_MUTE = re.compile(r"^(?:please )?(?:mute|unmute)(?: (?:it|the sound|the volume|everything))?$")
_MOVE = re.compile(
    r"^(?:please )?(?:move|send|put|throw|shift) (?P<what>[a-z0-9 .+#-]{2,30}?) "
    r"(?:over )?(?:to|onto|on) (?:my |the )?(?P<where>[a-z0-9 -]{2,20}?) (?:monitor|screen|display)$"
)
_WINDOW = re.compile(
    r"^(?:please )?(?P<act>maximi[sz]e|minimi[sz]e|snap)(?: (?:this|that|the current|current))?(?: window| app)?"
    r"(?: (?:to )?(?:the )?(?P<side>left|right)(?: side| half)?)?$"
)


@dataclass
class Fast:
    say: str  # what Buddy says
    kind: str  # approve | deny | cancel | status | time | date | open | thanks | wake
    note: str = ""  # what the Claude brain should be told so its picture stays right


def strip_wake(text: str, name: str) -> str:
    """Drop "Hey Buddy," from the front and ", Buddy" from the end."""
    n = re.escape(name.lower())
    t = text.strip()
    t = re.sub(rf"^(?:(?:hey|hi|ok|okay|yo)[\s,.!]*)?{n}\b[\s,.!?:;-]*", "", t, flags=re.I)
    t = re.sub(rf"[\s,.!?:;-]*\b{n}[\s.!?]*$", "", t, flags=re.I)
    return t.strip()


def _norm(t: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9' ]+", " ", t.lower().replace("\u2019", "'")).split())


def _clock(now: datetime) -> str:
    h = now.hour % 12 or 12
    return f"{h}:{now.minute:02d} {'AM' if now.hour < 12 else 'PM'}"


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _duration(seconds: int) -> str:
    if seconds < 90:
        return f"{seconds} seconds"
    return f"{round(seconds / 60)} minutes"


def _clip(text: str, n: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def _is_target(target: str, apps: dict[str, str]) -> bool:
    return target in apps or bool(re.match(r"^(https?://)?[\w-]+(\.[\w-]+)+(/\S*)?$", target))


async def route(
    text: str,
    *,
    name: str,
    worker: Any,
    apps: dict[str, str],
    opener: Callable[[str, dict[str, str]], bool],
    now: Callable[[], datetime] = datetime.now,
    desktop: Any = None,
    open_dashboard: Callable[[], Any] | None = None,
) -> Fast | None:
    """The local answer to `text`, or None to let Claude handle it."""
    if text.lstrip().startswith(
        "["
    ):  # [task update] / [approval needed]: system messages, not speech
        return None
    raw = strip_wake(text, name).strip(" .,!?;:")
    norm = _norm(raw)
    if not norm:
        return Fast("Yeah?", "wake") if text.strip() else None

    tasks = list(getattr(worker, "tasks", {}).values())
    pending = [t for t in tasks if t.approval and not t.approval.future.done()]
    if len(pending) == 1 and (norm in YES or norm in NO):
        t, ok = pending[0], norm in YES
        if worker.answer_approval(t.id, ok):
            word = "granted" if ok else "denied"
            return Fast(
                "Okay, go ahead." if ok else "Okay, I won't.",
                "approve" if ok else "deny",
                f"The user said {'yes' if ok else 'no'}; approval for task {t.id} was {word}.",
            )
        return None

    if norm in THANKS:
        return Fast("Anytime.", "thanks")

    running = [t for t in tasks if t.status in ("running", "needs_approval")]
    if _CANCEL.match(norm):
        if len(running) == 1:
            await worker.cancel(running[0].id)
            return Fast(
                f"Cancelled task {running[0].id}.",
                "cancel",
                f"The user cancelled task {running[0].id}.",
            )
        if not running:
            return Fast("Nothing is running.", "cancel")
        return None  # several running: Claude asks which

    if _STATUS.match(norm):
        return _status(worker, running, tasks)

    if _TIME.match(norm):
        return Fast(f"It's {_clock(now())}.", "time")
    if _DATE.match(norm):
        d = now()
        return Fast(f"Today is {d:%A}, {d:%B} {_ordinal(d.day)}.", "date")

    if open_dashboard and _DASHBOARD.match(norm):
        await asyncio.to_thread(open_dashboard)
        return Fast("Opening the dashboard.", "open", "Opened Buddy's dashboard for the user.")

    if m := _OPEN.match(raw.lower()):
        target = m.group(1).strip(" .,!?")
        # With the desktop on, any Start Menu app can match; otherwise only your [apps] and domains.
        if (_is_target(target, apps) or (desktop is not None and target not in _NOT_APPS)) and (
            await asyncio.to_thread(opener, target, apps)
        ):
            return Fast(f"Opening {target}.", "open", f"Opened {target} for the user.")
        return None

    if desktop is not None:
        return await _desktop_fast(norm, desktop)
    return None


async def _desktop_fast(norm: str, desktop: Any) -> Fast | None:
    """Media keys, YouTube and window moves. A refusal Buddy can explain is spoken; any other error
    returns None so Claude gets a go instead."""
    try:
        if m := _PLAY_YT.match(norm):
            hit = await asyncio.to_thread(desktop.play_video, m[1])
            title = _clip(hit.get("title", ""), 60)
            return Fast(
                f"Playing {title}." if title else "Playing it on YouTube.",
                "play",
                f"Opened a YouTube video for the user: {title or m[1]}.",
            )
        media = (
            (_PAUSE, "playpause", 1, "Paused."),
            (_RESUME, "playpause", 1, "Playing."),
            (_NEXT, "nexttrack", 1, "Next."),
            (_PREV, "prevtrack", 1, "Going back."),
            (_VOL_UP, "volumeup", 5, "Louder."),
            (_VOL_DOWN, "volumedown", 5, "Quieter."),
            (_MUTE, "mute", 1, "Done."),
        )
        for pattern, key, times, say in media:
            if pattern.match(norm):
                await asyncio.to_thread(desktop.media, key, times)
                return Fast(say, "media", f"Pressed the {key} media key for the user.")
        if m := _MOVE.match(norm):
            what = re.sub(r"^(?:the |my )", "", m["what"])
            title = (
                ""
                if what
                in (
                    "this",
                    "that",
                    "this window",
                    "that window",
                    "current",
                    "the current window",
                    "current window",
                    "this app",
                    "that app",
                )
                else what
            )
            res = await asyncio.to_thread(desktop.window, "move", title, m["where"])
            return Fast("Done.", "window", f"Moved a window for the user: {res}.")
        if m := _WINDOW.match(norm):
            act = m["act"][:3]
            if act == "sna":
                if not m["side"]:
                    return None
                action = f"snap_{m['side']}"
            else:
                action = "maximize" if act == "max" else "minimize"
            await asyncio.to_thread(desktop.window, action, "", "")
            return Fast("Done.", "window", f"Did '{action}' to the window in front.")
    except Exception as e:
        if getattr(e, "spoken", False):
            return Fast(str(e), "desktop")
        return None
    return None


def _status(worker: Any, running: list[Any], tasks: list[Any]) -> Fast:
    if running:
        parts = []
        for t in running[:2]:
            secs = round(time.monotonic() - t.started)
            if t.approval:
                parts.append(f"Task {t.id} is waiting for your approval to {t.approval.summary}.")
            else:
                parts.append(
                    f"Task {t.id} has been running for {_duration(secs)}. It is {_clip(t.last_activity, 100)}."
                )
        if len(running) > 2:
            parts.append(f"{len(running) - 2} more are running.")
        return Fast(" ".join(parts), "status")
    if tasks:
        last = tasks[-1]
        result = _clip(last.result or "", 300)
        return Fast(f"Task {last.id} {last.status}. {result}".strip(), "status")
    return Fast("Nothing is running, and there are no recent tasks.", "status")
