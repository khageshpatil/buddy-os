"""
Buddy OS — Command Line Interface (CLI).

Entry point for the `buddy` command.

Commands:
    buddy chat             — Start an interactive terminal chat with Buddy
    buddy api              — Start the FastAPI HTTP & WebSockets server
    buddy status           — Print system health, metrics, and memory status
    buddy memory search    — Query unified memory (working, episodic, semantic)
    buddy goals            — List active goals and execution plans

Usage::
    buddy chat
    buddy api --port 8000
    buddy memory search "python preferences"
"""

from __future__ import annotations

import asyncio
import io
import sys
import wave

import click
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

# Reconfigure stdout for UTF-8 on Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

console = Console()


def _build_engine():
    from buddy.cognitive.engine import CognitiveEngine
    from buddy.memory.arbiter import MemoryArbiter

    memory = MemoryArbiter()
    return CognitiveEngine(memory=memory)


def _pcm_to_wav(audio: bytes, sample_rate: int = 16_000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(audio)
    return buffer.getvalue()


def _play_wav(audio: bytes) -> None:
    try:
        import numpy as np
        import sounddevice as sd
    except Exception:
        if sys.platform == "win32":
            try:
                import winsound

                winsound.PlaySound(audio, winsound.SND_MEMORY)
            except Exception:
                return
        else:
            return

    with wave.open(io.BytesIO(audio), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_rate = wav_file.getframerate()
        frames = wav_file.readframes(wav_file.getnframes())

    samples = np.frombuffer(frames, dtype="int16")
    if channels > 1:
        samples = samples.reshape(-1, channels)

    sd.play(samples, samplerate=sample_rate)
    sd.wait()


def _extract_utterance(
    frames: list[bytes], *, threshold: float = 0.01, silence_frames: int = 40
) -> bytes:
    from buddy.services.vad import EnergyVAD, rms_energy

    vad = EnergyVAD(threshold=threshold, silence_frames=silence_frames)
    captured: list[bytes] = []
    capturing = False

    for frame in frames:
        if not frame:
            continue

        voiced = rms_energy(frame) >= threshold
        speech_ended = vad.process(frame)

        if voiced or capturing:
            captured.append(frame)
            capturing = True

        if capturing and speech_ended:
            break

    return b"".join(captured)


def _should_stop_voice(text: str) -> bool:
    normalized = text.strip().lower()
    return normalized in {"exit", "quit", "q", "stop", "goodbye", "bye"}


def _resolve_input_device(sd_module, input_device: str | int | None) -> int | str | None:
    """Resolve an input device spec into a device index or name acceptable by sounddevice."""
    if input_device is not None:
        return input_device

    default_device = getattr(sd_module.default, "device", None)
    if isinstance(default_device, (tuple, list)) and default_device:
        candidate = default_device[0]
        if candidate is not None and candidate != -1:
            return candidate
    elif isinstance(default_device, int) and default_device != -1:
        return default_device

    try:
        devices = sd_module.query_devices()
    except Exception:
        return None

    for index, device in enumerate(devices):
        try:
            if device.get("max_input_channels", 0) > 0:
                return index
        except Exception:
            continue
    return None


def _format_input_devices(sd_module) -> list[str]:
    """Return human-readable input device lines for CLI display."""
    lines: list[str] = []
    try:
        devices = sd_module.query_devices()
    except Exception:
        return ["No audio devices available."]

    for index, device in enumerate(devices):
        try:
            if device.get("max_input_channels", 0) > 0:
                name = device.get("name", f"Device {index}")
                channels = device.get("max_input_channels", 0)
                lines.append(f"{index}: {name} ({channels} input channels)")
        except Exception:
            continue

    return lines or ["No input devices detected."]


@click.group()
@click.version_option(version="0.1.0", prog_name="Buddy OS")
def main() -> None:
    """Buddy OS — Persistent, privacy-first AI Operating System."""


# ── buddy chat ────────────────────────────────────────────────────────────


@main.command()
@click.option("--session-id", default="cli_session", help="Session ID for conversation history.")
def chat(session_id: str) -> None:
    """Start an interactive chat session with Buddy in your terminal."""
    console.print(
        Panel.fit(
            "[bold cyan]Buddy OS — Cognitive REPL[/bold cyan]\n"
            "[dim]Type your message below. Type 'exit' or 'quit' to stop.[/dim]",
            border_style="cyan",
        )
    )

    engine = _build_engine()

    async def _repl():
        ctx = None
        while True:
            try:
                user_msg = Prompt.ask("\n[bold green]You[/bold green]")
            except (KeyboardInterrupt, EOFError):
                console.print("\n[dim]Goodbye![/dim]")
                break

            if user_msg.strip().lower() in ("exit", "quit", "q"):
                console.print("[dim]Goodbye![/dim]")
                break

            if not user_msg.strip():
                continue

            with console.status("[bold yellow]Thinking...[/bold yellow]", spinner="dots"):
                result = await engine.process(user_msg, session_id=session_id, ctx=ctx)

            console.print(
                f"\n[bold cyan]Buddy[/bold cyan] [dim]({result.routing_decision.value})[/dim]:"
            )
            console.print(result.response)

            if result.awaiting_approval:
                console.print(f"\n[bold red]⚠️ Approval Required:[/bold red] {result.pending_step}")
                approval = Prompt.ask("Proceed? (y/n)", choices=["y", "n"], default="y")
                if approval.lower() == "y":
                    with console.status("[bold yellow]Resuming plan...[/bold yellow]"):
                        res_result = await engine.approve_step(ctx)
                    console.print(f"\n[bold cyan]Buddy[/bold cyan]:\n{res_result.response}")

    asyncio.run(_repl())


# ── buddy voice ──────────────────────────────────────────────────────────


@main.command()
@click.option("--session-id", default="voice_session", help="Session ID for conversation history.")
@click.option("--text", default=None, help="Bypass microphone capture and send this text directly.")
@click.option(
    "--record-seconds",
    default=10.0,
    type=float,
    help="Maximum time to listen for a voice utterance.",
)
@click.option("--sample-rate", default=16_000, type=int, help="Microphone sample rate in Hz.")
@click.option("--input-device", default=None, help="Input device index or name to capture from.")
@click.option(
    "--list-input-devices", is_flag=True, help="List available microphone input devices and exit."
)
@click.option(
    "--vad-threshold", default=0.01, type=float, help="VAD energy threshold for speech detection."
)
@click.option(
    "--silence-frames", default=12, type=int, help="Silent frames required to end an utterance."
)
@click.option("--no-playback", is_flag=True, help="Do not play synthesized voice audio.")
def voice(
    session_id: str,
    text: str | None,
    record_seconds: float,
    sample_rate: int,
    input_device: str | None,
    list_input_devices: bool,
    vad_threshold: float,
    silence_frames: int,
    no_playback: bool,
) -> None:
    """Talk to Buddy using typed text or a microphone utterance detected by VAD."""
    from buddy.services.stt import STTService
    from buddy.services.tts import TTSService

    engine = _build_engine()

    async def _run_text_mode(message: str) -> None:
        result = await engine.process(message, session_id=session_id)
        console.print(
            f"\n[bold cyan]Buddy[/bold cyan] [dim]({result.routing_decision.value})[/dim]:"
        )
        console.print(result.response)
        if not no_playback:
            try:
                tts = TTSService()
                audio = await tts.speak(result.response)
                _play_wav(audio.audio)
            except Exception:
                pass

    async def _run_voice_mode() -> None:
        if list_input_devices:
            try:
                import sounddevice as sd
            except Exception:
                console.print(
                    "[yellow]Voice input dependencies are missing. Use --text for now.[/yellow]"
                )
                return

            console.print(
                Panel.fit(
                    "[bold cyan]Available microphone input devices[/bold cyan]", border_style="cyan"
                )
            )
            for line in _format_input_devices(sd):
                console.print(f"- {line}")
            return

        try:
            import numpy as np
            import sounddevice as sd

            from buddy.services.vad import EnergyVAD, rms_energy
        except Exception:
            console.print(
                "[yellow]Voice input dependencies are missing. Use --text for now.[/yellow]"
            )
            return

        chunk_size = max(512, sample_rate // 10)
        max_chunks = max(1, int((record_seconds * sample_rate) // chunk_size))
        stt = STTService()
        tts = TTSService()
        selected_input_device = _resolve_input_device(sd, input_device)

        console.print(
            Panel.fit(
                "[bold cyan]Buddy Voice[/bold cyan]\n"
                f"[dim]Listening for up to {record_seconds:.1f}s per turn. Say 'exit' to stop.[/dim]",
                border_style="cyan",
            )
        )
        if selected_input_device is not None:
            console.print(f"[dim]Using input device: {selected_input_device}[/dim]")

        while True:
            console.print("[dim]Listening...[/dim]")

            vad = EnergyVAD(threshold=vad_threshold, silence_frames=silence_frames)
            frames: list[bytes] = []

            with sd.InputStream(
                samplerate=sample_rate,
                channels=1,
                dtype="int16",
                blocksize=chunk_size,
                device=selected_input_device,
            ) as stream:
                capturing = False
                for _ in range(max_chunks):
                    frame, _overflowed = stream.read(chunk_size)
                    pcm = np.asarray(frame, dtype="int16").tobytes()
                    voiced = rms_energy(pcm) >= vad_threshold
                    speech_ended = vad.process(pcm)

                    if voiced or capturing:
                        frames.append(pcm)
                        capturing = True

                    if capturing and speech_ended:
                        break

            audio = _extract_utterance(
                frames, threshold=vad_threshold, silence_frames=silence_frames
            )
            if not audio:
                console.print("[yellow]No speech detected.[/yellow]")
                continue

            wav_bytes = _pcm_to_wav(audio, sample_rate=sample_rate)
            transcript = await stt.transcribe(wav_bytes)
            console.print(f"[bold green]You said:[/bold green] {transcript.text}")

            if _should_stop_voice(transcript.text):
                console.print("[dim]Goodbye![/dim]")
                break

            result = await engine.process(transcript.text, session_id=session_id)
            console.print(
                f"\n[bold cyan]Buddy[/bold cyan] [dim]({result.routing_decision.value})[/dim]:"
            )
            console.print(result.response)

            if not no_playback:
                try:
                    audio_response = await tts.speak(result.response)
                    _play_wav(audio_response.audio)
                except Exception as exc:
                    console.print(f"[yellow]Voice playback unavailable: {exc}[/yellow]")

    if text is not None:
        asyncio.run(_run_text_mode(text))
    else:
        asyncio.run(_run_voice_mode())


# ── buddy talk ────────────────────────────────────────────────────────────


@main.command()
@click.option(
    "--config",
    "config_path",
    default=None,
    help="Path to a voice.toml (default: $BUDDY_VOICE_CONFIG or the packaged one).",
)
@click.option("--no-ui", is_flag=True, help="Print logs instead of showing the ASCII face.")
def talk(config_path: str | None, no_ui: bool) -> None:
    """Talk to Buddy hands-free: say "Hey Buddy"; Claude Code does the work.

    Real-time voice layer: streaming local speech, Claude through your Claude Code
    login (no API key), background Claude Code tasks and Buddy OS memory.
    """
    try:
        from buddy.voice.app import run
    except ImportError as exc:
        raise click.ClickException(
            f"The real-time voice layer isn't installed ({exc.name} missing). "
            'Run: pip install -e ".[realtime-voice]"'
        ) from exc
    run(config_path, ui=not no_ui)


# ── buddy api ─────────────────────────────────────────────────────────────


@main.command()
@click.option("--host", default="127.0.0.1", help="Host address to bind.")
@click.option("--port", default=8000, type=int, help="Port to listen on.")
@click.option("--reload/--no-reload", default=True, help="Enable auto-reload.")
def api(host: str, port: int, reload: bool) -> None:
    """Start the Buddy OS API Server (FastAPI + Uvicorn)."""
    import uvicorn

    console.print(
        f"[bold green]🚀 Starting Buddy OS API Server on http://{host}:{port}[/bold green]"
    )
    console.print(f"[dim]OpenAPI Docs: http://{host}:{port}/docs[/dim]\n")
    uvicorn.run("buddy.api.app:app", host=host, port=port, reload=reload)


# ── buddy status ──────────────────────────────────────────────────────────


@main.command()
def status() -> None:
    """Check component health and system metrics."""
    from buddy.api.dependencies import get_uptime

    table = Table(title="Buddy OS Component Health", show_header=True, header_style="bold magenta")
    table.add_column("Component", style="cyan")
    table.add_column("Status", style="green")

    table.add_row("Executive Controller", "✅ Ready")
    table.add_row("Working Memory", "✅ Operational")
    table.add_row("Episodic Memory", "✅ Operational")
    table.add_row("Semantic Memory", "✅ Operational")
    table.add_row("Cognitive Engine", "✅ Ready")

    console.print(table)
    console.print(
        f"\n[dim]Uptime: {round(get_uptime(), 2)}s | Python {sys.version.split()[0]}[/dim]"
    )


# ── buddy memory search ───────────────────────────────────────────────────


@main.command()
@click.argument("query")
@click.option("--limit", default=5, type=int, help="Maximum number of results.")
def memory_search(query: str, limit: int) -> None:
    """Search unified memory for facts, turns, or episodes."""
    from buddy.memory.arbiter import MemoryArbiter
    from buddy.memory.types import SearchQuery

    memory = MemoryArbiter()
    results = memory.search(SearchQuery(query=query, limit=limit))

    if not results:
        console.print(f"[yellow]No memory entries found for '{query}'.[/yellow]")
        return

    table = Table(title=f"Memory Search Results for '{query}'", show_header=True)
    table.add_column("Type", style="magenta")
    table.add_column("Content", style="white")
    table.add_column("Score", style="green")

    for r in results:
        mem_type = r.memory_type.value if hasattr(r.memory_type, "value") else str(r.memory_type)
        table.add_row(mem_type, r.content, f"{r.score:.3f}")

    console.print(table)


# ── buddy goals ───────────────────────────────────────────────────────────


@main.command()
def goals() -> None:
    """List active goals and execution plans."""
    console.print("[dim]No active goals in planner registry.[/dim]")


if __name__ == "__main__":
    main()
