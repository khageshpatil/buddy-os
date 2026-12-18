"""Buddy OS real-time voice layer: talk to Buddy, Claude Code does the work.

    mic -> mic gate -> speech-to-text -> "Hey Buddy?" + turn detection -> Claude (voice brain)
        -> text-to-speech -> speakers

The voice brain only talks. Real work (code, files, commands, web research) goes to
Claude Code through worker.py and runs in the background, so a 3-minute task never
makes you wait 3 minutes for Buddy to answer you. Buddy OS memory (memory.py) keeps
facts about you and past conversations between runs.

Both Claude roles use the account Claude Code is signed in with on this PC. No API key
is used, even if one is set, so nothing is billed outside your Claude plan.

Run:  buddy talk          (settings: voice.toml next to this file, or BUDDY_VOICE_CONFIG)
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import os
import re
import subprocess
import sys
import webbrowser
from pathlib import Path

import tomllib
from dotenv import load_dotenv
from loguru import logger
from pipecat.audio.turn.smart_turn.base_smart_turn import SmartTurnParams
from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import LocalSmartTurnAnalyzerV3
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import LLMMessagesAppendFrame, TTSSpeakFrame
from pipecat.observers.user_bot_latency_observer import UserBotLatencyObserver
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.transports.local.audio import LocalAudioTransport, LocalAudioTransportParams
from pipecat.turns.user_start.wake_phrase_user_turn_start_strategy import (
    WakePhraseUserTurnStartStrategy,
)
from pipecat.turns.user_stop.speech_timeout_user_turn_stop_strategy import (
    SpeechTimeoutUserTurnStopStrategy,
)
from pipecat.turns.user_stop.turn_analyzer_user_turn_stop_strategy import (
    TurnAnalyzerUserTurnStopStrategy,
)
from pipecat.turns.user_turn_strategies import UserTurnStrategies
from pipecat.workers.runner import WorkerRunner

from buddy.config import get_settings
from buddy.voice.audio_recover import make_output_resilient
from buddy.voice.brain import ClaudeCodeBrain
from buddy.voice.events import bus
from buddy.voice.gate import ConversationState, WakeWordGate
from buddy.voice.memory import VoiceMemory
from buddy.voice.speech import make_stt, make_tts, stt_decides_turns
from buddy.voice.trim import SilenceTrimmer
from buddy.voice.worker import ClaudeCodeWorker

HERE = Path(__file__).parent
FOLLOWUP_TAG = "(buddy asked something)"


def config_path(path: str | Path | None = None) -> Path:
    """An explicit path, else $BUDDY_VOICE_CONFIG, else the voice.toml shipped next to this file."""
    return Path(path or os.getenv("BUDDY_VOICE_CONFIG") or HERE / "voice.toml")


def load_config(path: str | Path | None = None) -> dict:
    with open(config_path(path), "rb") as f:
        return tomllib.load(f)


def data_dir() -> Path:
    """Buddy OS data directory (BUDDY_DATA_DIR, default ./data), made absolute."""
    return Path(get_settings().buddy_data_dir).expanduser().resolve()


def use_claude_login_only():
    """Make Claude Code sign in with your Claude account, never an API key."""
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        if os.environ.pop(var, None):
            logger.info(f"Ignoring {var}: Buddy uses your Claude login, not API billing.")
    if not (Path.home() / ".claude" / ".credentials.json").exists():
        logger.warning(
            "No Claude Code sign-in found. Sign in to Claude Code on this PC first, then restart Buddy."
        )


class Announcer:
    """Speaks background-task news, but only when nobody is talking."""

    def __init__(self, state: ConversationState, keep_listening, ui=None, direct: bool = True):
        self.state, self.keep_listening, self.ui = state, keep_listening, ui
        self.direct = (
            direct  # speak task results and approval questions as they are, with no Claude call
        )
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self.pipeline: PipelineWorker | None = None
        self.brain = None  # set after construction; told what was said so its picture stays right

    async def notify(self, text: str):
        logger.info(f"Claude Code -> {text[:200]}")
        if self.ui:
            self.ui.task_note(text.split("] ", 1)[-1][:160])
        await self.queue.put(text)

    async def run(self):
        while True:
            text = await self.queue.get()
            while not self.state.idle():  # noqa: ASYNC110  (idle comes from frames; polled)
                await asyncio.sleep(0.25)
            self.keep_listening()  # let the user answer without the wake phrase
            spoken = getattr(text, "spoken", None) if self.direct else None
            if spoken:
                # The worker already wrote this to be spoken: say it, skip the Claude turn (~1 s and ~3k tokens).
                bus.emit("announce", said=spoken)
                if self.brain:
                    self.brain.note(f'You already told the user, out loud: "{spoken}"', said=spoken)
                await self.pipeline.queue_frames([TTSSpeakFrame(spoken)])
            else:
                await self.pipeline.queue_frames(
                    [
                        LLMMessagesAppendFrame(
                            messages=[{"role": "user", "content": text}], run_llm=True
                        )
                    ]
                )


def pick_speaker(cfg: dict) -> tuple[int | None, int]:
    """Use Windows' low-latency audio path (WASAPI, ~22 ms buffer) instead of the default (MME, ~93 ms).

    WASAPI only opens at the speaker's own sample rate, so the pipeline outputs at that rate.
    Returns (device index or None for the default device, output sample rate).
    """
    if cfg.get("audio", {}).get("output_api", "wasapi") != "wasapi" or sys.platform != "win32":
        return None, 24000
    import pyaudio

    p = pyaudio.PyAudio()
    try:
        dev = p.get_device_info_by_index(
            p.get_host_api_info_by_type(pyaudio.paWASAPI)["defaultOutputDevice"]
        )
        rate = int(dev["defaultSampleRate"])
        test = p.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=rate,
            output=True,
            output_device_index=dev["index"],
        )
        latency = test.get_output_latency()
        test.close()
        logger.info(
            f"Speaker: {dev['name']} via WASAPI at {rate} Hz ({latency * 1000:.0f} ms buffer)"
        )
        return dev["index"], rate
    except Exception as e:
        logger.warning(f"Low-latency audio output unavailable ({e}); using the default audio path.")
        return None, 24000
    finally:
        p.terminate()


def open_target(target: str, apps: dict[str, str], desktop=None) -> bool:
    t = target.strip()
    if desktop is not None:  # your [apps], websites, and anything in the Start Menu
        return desktop.open(t) is not None
    if t.lower() in apps:
        # Only commands listed in your own voice.toml [apps] can run here.
        subprocess.Popen(apps[t.lower()], shell=True)  # noqa: S602
        return True
    if re.match(r"^(https?://)?[\w-]+(\.[\w-]+)+(/\S*)?$", t):
        webbrowser.open(t if t.startswith("http") else f"https://{t}")
        return True
    return False


async def watch_keys(gate: WakeWordGate, runner: WorkerRunner):
    """space = stop talking, q = quit (Windows console)."""
    try:
        import msvcrt
    except ImportError:
        return
    while True:
        await asyncio.sleep(0.05)
        while msvcrt.kbhit():
            ch = msvcrt.getwch()
            if ch == " ":
                await gate.broadcast_interruption()
            elif ch.lower() == "q":
                await runner.cancel()
                return


def run(config: str | Path | None = None, *, ui: bool = True) -> None:
    """Entry point for `buddy talk`."""
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main(config, ui=ui))


async def main(config: str | Path | None = None, *, ui: bool = True):
    load_dotenv()  # Buddy OS .env; only cloud speech keys (Deepgram, Cartesia) are used here
    cfg = load_config(config)
    name = cfg.get("assistant_name", "Buddy")
    act = cfg["activation"]
    use_ui = ui and cfg.get("ui", {}).get("enabled", True) and sys.stdout.isatty()

    logger.remove()
    level = os.getenv("BUDDY_LOG", "INFO")
    log_file = data_dir() / "logs" / "voice.log"
    if use_ui:
        logger.add(log_file, level=level, rotation="5 MB", retention=2)
    else:
        logger.add(sys.stderr, level=level)
    use_claude_login_only()

    mem_cfg = cfg.get("memory", {})
    memory = None
    if mem_cfg.get("enabled", True):
        memory = VoiceMemory(
            data_dir() / "memory", save_conversations=mem_cfg.get("save_conversations", True)
        )
        logger.info(f"Memory: {memory.data_dir}")

    state = ConversationState()
    gate = WakeWordGate(state, act)
    ui = live = None
    if use_ui:
        from rich.live import Live

        from buddy.voice.ui import BuddyUI

        ui = BuddyUI(name, worker=None, mic_source=None, awake_fn=lambda: False)
        ui.status_note = "starting up, loading speech models…"
        live = Live(ui, refresh_per_second=12, screen=True)
        live.start()

    try:
        # How a turn starts: the wake phrase in the transcript ("wakephrase"), or every time you talk.
        wake = None
        start = None
        if act["mode"] == "wakephrase":
            wake = WakePhraseUserTurnStartStrategy(
                phrases=act["wake_phrases"], timeout=act["followup_seconds"]
            )
            start = [wake]

            @wake.event_handler("on_wake_phrase_detected")
            async def _woke(_strategy, phrase):
                if phrase != FOLLOWUP_TAG:
                    logger.info(f"Wake phrase heard: {phrase}")
                    gate.chime()

        def awake() -> bool:
            if act["mode"] == "wakephrase":
                return wake.state.value == "awake"
            if act["mode"] == "wakeword":
                return gate.awake
            return True

        def keep_listening():
            if wake is not None:
                wake._transition_to_awake(FOLLOWUP_TAG)  # no public way to wake it yet
            gate.open_for_followup(15)

        desktop = None
        if cfg.get("desktop", {}).get("enabled", False):
            from buddy.voice.desktop import Desktop

            desktop = Desktop(cfg["desktop"], cfg.get("apps", {}))
            desktop.warm()  # index Start Menu apps in the background so "open spotify" is instant
            logger.info(
                "Desktop control on: Buddy can see the screen, "
                + ("click and type, " if desktop.allow_input else "")
                + "move windows and open any app"
            )

        fp = cfg.get("fastpath", {})
        announcer = Announcer(
            state, keep_listening, ui, direct=fp.get("direct_announcements", True)
        )
        worker = ClaudeCodeWorker(cfg["worker"], notify=announcer.notify)
        brain = ClaudeCodeBrain(
            cfg["brain"],
            name,
            worker,
            cfg.get("apps", {}),
            functools.partial(open_target, desktop=desktop),
            memory=memory,
            fastpath=fp.get("enabled", True),
            desktop=desktop,
        )
        announcer.brain = brain

        # How a turn ends: Silero hears a short pause, then Smart Turn (Pipecat's default stop strategy)
        # judges from your voice whether you're done, so short pauses don't cut you off.
        turns = cfg["turns"]
        stop = None
        if not turns["smart_turn"] and not stt_decides_turns(cfg["speech"]):
            stop = [SpeechTimeoutUserTurnStopStrategy(user_speech_timeout=0.6)]
        elif turns["smart_turn"] and not stt_decides_turns(cfg["speech"]):
            # Pipecat's default waits up to 3 s of silence before it gives up on "not finished yet",
            # which showed up as 2.8 s turn-detection stalls. Cap it at smart_turn_max_silence.
            stop = [
                TurnAnalyzerUserTurnStopStrategy(
                    turn_analyzer=LocalSmartTurnAnalyzerV3(
                        params=SmartTurnParams(
                            stop_secs=float(turns.get("smart_turn_max_silence", 1.2))
                        )
                    )
                )
            ]
        strategies = UserTurnStrategies(start=start, stop=stop) if (start or stop) else None
        user_agg, assistant_agg = LLMContextAggregatorPair(
            LLMContext(),
            user_params=LLMUserAggregatorParams(
                vad_analyzer=SileroVADAnalyzer(
                    params=VADParams(stop_secs=turns["vad_stop_seconds"])
                ),
                user_turn_strategies=strategies,
            ),
        )

        speaker_index, out_rate = pick_speaker(cfg)
        transport = LocalAudioTransport(
            LocalAudioTransportParams(
                audio_in_enabled=True,
                audio_out_enabled=True,
                output_device_index=speaker_index,
                # Bigger chunks play smoother on some speakers; smaller ones start a little sooner.
                audio_out_10ms_chunks=max(1, int(cfg.get("audio", {}).get("chunk_ms", 40)) // 10),
                audio_out_volume=float(cfg.get("audio", {}).get("volume", 1.8)),
            )
        )
        mic = transport.input()
        make_output_resilient(transport.output())  # reopen the speaker if Windows drops it

        pipeline = Pipeline(
            [
                mic,
                gate,
                make_stt(cfg),
                user_agg,
                brain,
                make_tts(cfg["speech"]),
                SilenceTrimmer(),  # removes the ~0.5 s of padding local voices put before each sentence
                transport.output(),
                assistant_agg,
            ]
        )

        latency = UserBotLatencyObserver()

        @latency.event_handler("on_latency_measured")
        async def _total(_observer, seconds):
            if ui:
                ui.latency(total=seconds)

        @latency.event_handler("on_latency_breakdown")
        async def _breakdown(_observer, breakdown):
            lines = breakdown.turn_contribution_lines()
            logger.info("Reply latency:\n  " + "\n  ".join(lines))
            from buddy.voice.dashboard import latency_event

            bus.emit("latency", **latency_event(breakdown.total_secs, lines))
            if ui:
                ui.latency(lines=lines)

        observers = [
            state,
            latency,
        ]  # no transcript logger: it would write room conversation to disk
        dash_cfg = cfg.get("dashboard", {})
        dash_tasks: list[asyncio.Task] = []
        if dash_cfg.get("enabled", False):
            from buddy.voice.dashboard import Dashboard, DashboardObserver

            dash = Dashboard(
                dash_cfg,
                data_dir=data_dir(),
                worker=worker,
                memory=memory,
                name=name,
                info={
                    "brain": cfg["brain"]["model"],
                    "worker": cfg["worker"]["model"],
                    "deep": cfg["worker"].get("deep_model", ""),
                    "desktop": desktop is not None,
                },
            )
            dash.note = brain.note
            dash.observer = DashboardObserver(mic, awake)
            observers.append(dash.observer)
            dash_tasks.append(asyncio.create_task(dash.serve()))
            brain.open_dashboard = (
                dash.open_window
            )  # "open the dashboard": the same window, brought forward
            if dash.mode in ("app", "tab"):
                dash_tasks.append(
                    asyncio.create_task(
                        dash.open_window_when_ready(minimized=dash_cfg.get("start_minimized", True))
                    )
                )
        if ui:
            ui.worker, ui.mic_source, ui.awake_fn = worker, mic, awake
            observers.append(ui)

        pw = PipelineWorker(
            pipeline,
            params=PipelineParams(
                audio_in_sample_rate=16000,
                audio_out_sample_rate=out_rate,
                enable_metrics=True,
                enable_usage_metrics=True,
            ),
            observers=observers,
            idle_timeout_secs=None,  # an assistant waits for you indefinitely
            enable_rtvi=False,
        )
        announcer.pipeline = pw
        background = [asyncio.create_task(announcer.run()), *dash_tasks]

        hint = {
            "wakephrase": f"Say 'Hey {name}, ...'",
            "wakeword": "Say the wake word",
            "always": "Just talk",
        }
        logger.info(f"{name} is listening. {hint[act['mode']]}. Ctrl+C to quit.")
        if ui:
            ui.status_note = ""
        await pw.queue_frames([TTSSpeakFrame(f"{name} online.")])

        runner = WorkerRunner(handle_sigint=sys.platform != "win32")
        await runner.add_workers(pw)
        if ui:
            background.append(asyncio.create_task(watch_keys(gate, runner)))
        try:
            await runner.run()
        finally:
            for t in background:
                t.cancel()
    finally:
        if live:
            live.stop()
        if memory:
            memory.archive()  # this conversation becomes a searchable episode on disk


if __name__ == "__main__":
    run()
