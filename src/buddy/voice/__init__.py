"""Buddy OS real-time voice layer.

Say "Hey Buddy", talk, and hear the answer; real work runs in Claude Code in the
background. Start it with `buddy talk`. Needs the `realtime-voice` extra:

    pip install -e ".[realtime-voice]"

Modules: app (pipeline and entry point), brain (voice brain on Claude Code),
worker (Claude Code tasks), memory (Buddy OS long-term memory), gate (mic gate),
stt_stream (streaming speech-to-text), speech (engine switch), trim (silence
trimming), ui (ASCII face), cuda_libs (GPU libraries for Whisper).
"""
