"""
Buddy API — Voice Routes.

Endpoints:
    POST  /v1/voice/transcribe    — Transcribe uploaded audio file → text
    POST  /v1/voice/speak         — Synthesise text → audio file (WAV/MP3)
    WS    /v1/voice/stream        — Real-time WebSocket voice conversation

WebSocket Protocol (voice/stream):
    Client → Server:
        Binary frame:  Raw PCM audio bytes (16-bit mono, 16 kHz)
        Text frame:    JSON control message e.g. {"cmd": "flush"} or {"cmd": "stop"}

    Server → Client:
        Text frames:   JSON messages e.g.
            {"type": "transcript",  "text": "Hello Buddy!"}
            {"type": "response",    "text": "Hi there!", "session_id": "..."}
            {"type": "audio",       "format": "wav",     "b64": "...base64..."}
            {"type": "error",       "message": "..."}
            {"type": "done"}
"""

from __future__ import annotations

import base64
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import Response

from buddy.api.dependencies import EngineDep, MemoryDep  # noqa: TCH001
from buddy.services.stt import ProviderUnavailableError as STTError
from buddy.services.stt import STTService
from buddy.services.tts import ProviderUnavailableError as TTSError
from buddy.services.tts import TTSService
from buddy.services.vad import EnergyVAD

router = APIRouter(prefix="/v1/voice", tags=["Voice"])

# Lazy singletons — created on first request
_stt_service: STTService | None = None
_tts_service: TTSService | None = None


def get_stt() -> STTService:
    global _stt_service
    if _stt_service is None:
        _stt_service = STTService()
    return _stt_service


def get_tts() -> TTSService:
    global _tts_service
    if _tts_service is None:
        _tts_service = TTSService()
    return _tts_service


# ── REST: Transcribe uploaded audio ──────────────────────────────────────


@router.post("/transcribe", summary="Transcribe audio file to text")
async def transcribe(
    file: UploadFile = File(..., description="Audio file (WAV, MP3, OGG, FLAC)"),
    language: str = Form("en"),
    stt: STTService = Depends(get_stt),
):
    """
    Transcribe an uploaded audio file to text.

    Returns:
        JSON with ``text``, ``language``, ``confidence``, ``provider``.
    """
    audio = await file.read()
    if not audio:
        raise HTTPException(status_code=400, detail="Empty audio file.")

    try:
        audio_format = "wav"
        if file.filename and "." in file.filename:
            audio_format = file.filename.rsplit(".", 1)[-1].lower()
        result = await stt.transcribe(audio, format=audio_format, language=language or None)
    except STTError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Transcription failed: {exc}") from exc

    return {
        "text": result.text,
        "language": result.language,
        "confidence": result.confidence,
        "duration_seconds": result.duration_seconds,
        "provider": result.provider,
    }


# ── REST: Speak text → audio ─────────────────────────────────────────────


@router.post("/speak", summary="Synthesise text to audio")
async def speak(
    text: str = Form(..., description="Text to synthesise"),
    voice: str | None = Form(None),
    format: str = Form("wav"),
    ssml: bool = Form(False),
    tts: TTSService = Depends(get_tts),
):
    """
    Convert text to speech and return audio bytes.

    Returns audio/wav (or audio/mpeg for MP3) directly.
    """
    if not text.strip():
        raise HTTPException(status_code=400, detail="Text cannot be empty.")

    try:
        result = await tts.speak(text, voice=voice, format=format, ssml=ssml)
    except TTSError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Synthesis failed: {exc}") from exc

    content_type = "audio/wav" if result.format == "wav" else "audio/mpeg"
    return Response(
        content=result.audio,
        media_type=content_type,
        headers={"X-Provider": result.provider, "X-Duration": str(result.duration_seconds)},
    )


# ── WebSocket: Real-time voice stream ────────────────────────────────────


@router.websocket("/stream")
async def voice_stream(
    websocket: WebSocket,
    engine: EngineDep,
    memory: MemoryDep,
    session_id: str = "voice_session",
):
    """
    Real-time bidirectional voice conversation via WebSocket.

    Protocol:
        Client sends binary audio frames (16-bit PCM mono, 16 kHz).
        Server accumulates frames until VAD detects end-of-speech,
        transcribes the utterance, runs it through the CognitiveEngine,
        and sends back JSON text + optionally synthesised audio.
    """
    await websocket.accept()
    stt = get_stt()
    tts = get_tts()
    vad = EnergyVAD(threshold=0.01, silence_frames=40)

    audio_buffer: list[bytes] = []

    async def send_json(data: dict[str, Any]) -> None:
        import json

        await websocket.send_text(json.dumps(data))

    try:
        await send_json({"type": "ready", "session_id": session_id})

        while True:
            try:
                msg = await websocket.receive()
            except WebSocketDisconnect:
                break

            # Binary frame = audio chunk
            if msg.get("type") == "websocket.disconnect":
                break

            if msg.get("bytes"):
                frame = msg["bytes"]
                audio_buffer.append(frame)
                speech_ended = vad.process(frame)

                if speech_ended and audio_buffer:
                    audio = b"".join(audio_buffer)
                    audio_buffer.clear()
                    vad.reset()

                    # Transcribe
                    try:
                        transcript = await stt.transcribe(audio)
                        await send_json({"type": "transcript", "text": transcript.text})
                    except STTError as e:
                        await send_json({"type": "error", "message": str(e)})
                        continue

                    # Run through cognitive engine
                    try:
                        result = await engine.process(transcript.text, session_id=session_id)
                        await send_json(
                            {
                                "type": "response",
                                "text": result.response,
                                "session_id": session_id,
                                "routing": result.routing_decision.value,
                            }
                        )
                    except Exception as e:
                        await send_json({"type": "error", "message": str(e)})
                        continue

                    # Synthesise response and send audio
                    try:
                        synth = await tts.speak(result.response)
                        b64 = base64.b64encode(synth.audio).decode("ascii")
                        await send_json(
                            {
                                "type": "audio",
                                "format": synth.format,
                                "sample_rate": synth.sample_rate,
                                "b64": b64,
                                "provider": synth.provider,
                            }
                        )
                    except TTSError:
                        pass  # TTS unavailable — response text already sent

            # Text frame = control message
            elif msg.get("text"):
                import json

                try:
                    ctrl = json.loads(msg["text"])
                except Exception:
                    await send_json({"type": "error", "message": "Invalid JSON control message."})
                    continue

                cmd = ctrl.get("cmd")
                if cmd == "flush":
                    audio_buffer.clear()
                    vad.reset()
                    await send_json({"type": "flushed"})
                elif cmd == "stop":
                    await send_json({"type": "done"})
                    break

    except WebSocketDisconnect:
        pass
    finally:
        # Avoid attempting a second close after a client disconnect.
        if websocket.client_state.name != "DISCONNECTED":
            await websocket.close()
