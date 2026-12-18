"""
Buddy Services — External service abstraction layer.

This package provides vendor-neutral abstractions for all external services.
Each abstraction hides provider-specific details behind a stable interface,
ensuring that swapping providers (e.g., OpenAI → Ollama) requires zero
changes to calling code.

Services:
- LLMService: Chat completion, tool calling, structured output
- EmbeddingService: Text-to-vector embedding generation
- STTService: Speech-to-text transcription
- TTSService: Text-to-speech synthesis

Supported Providers:
- LLM: Ollama (local), OpenAI, Anthropic, Gemini (via LiteLLM)
- Embeddings: Ollama (nomic-embed-text), OpenAI (text-embedding-3-small)
- STT: Whisper (local), LiveKit, Deepgram
- TTS: Piper (local), ElevenLabs

References:
    - docs/architecture/design-document.md (Section: Service Layer)
"""
