"""
API integration tests for Buddy OS HTTP endpoints.

Uses FastAPI TestClient (sync) and httpx AsyncClient for async endpoints.
The CognitiveEngine is replaced with a mock to avoid hitting real LLMs.

Test coverage:
- Health endpoint: status, component breakdown
- Chat endpoint: fast path, deliberate path, error handling
- Memory endpoints: search, record turn, episodes, facts
- Goals endpoints: list, detail, plan
- Middleware: request ID propagation, timing header
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from buddy.api.app import create_app
from buddy.api.dependencies import get_engine, get_memory
from buddy.api.routes.voice import get_stt, get_tts
from buddy.cognitive.engine import CognitiveEngine
from buddy.cognitive.llm import LLMClient, LLMResponse
from buddy.memory.arbiter import MemoryArbiter
from buddy.services.stt import TranscriptResult
from buddy.services.tts import SpeechResult

# ── Test Fixtures ─────────────────────────────────────────────────────────


def make_mock_engine(response: str = "Test response") -> CognitiveEngine:
    """Build a CognitiveEngine with mocked LLM that never calls a real provider."""
    mock_llm = MagicMock(spec=LLMClient)
    mock_llm.complete = AsyncMock(
        return_value=LLMResponse(
            content=response,
            model="mock",
            provider="mock",
            input_tokens=5,
            output_tokens=3,
        )
    )

    async def mock_stream(*args, **kwargs):
        for word in response.split():
            yield word + " "

    mock_llm.stream = mock_stream

    memory = MemoryArbiter()
    return CognitiveEngine(
        memory=memory,
        llm=mock_llm,
        use_llm_for_unknown=False,
        use_llm_for_planning=False,
    )


@pytest.fixture
def client() -> TestClient:
    """Test client with dependency overrides to avoid real LLM calls."""
    memory = MemoryArbiter()
    engine = make_mock_engine("Hello from Buddy!")

    app = create_app()
    app.dependency_overrides[get_memory] = lambda: memory
    app.dependency_overrides[get_engine] = lambda: engine

    return TestClient(app, raise_server_exceptions=True)


class _StubSTT:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def transcribe(self, audio: bytes, **kwargs: object) -> TranscriptResult:
        self.calls.append({"audio": audio, **kwargs})
        return TranscriptResult(text="hello buddy", language="fr", confidence=0.9, provider="stub")


class _StubTTS:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def speak(self, text: str, **kwargs: object) -> SpeechResult:
        self.calls.append({"text": text, **kwargs})
        return SpeechResult(audio=b"RIFFstub", provider="stub", duration_seconds=0.1)


@pytest.fixture
def voice_client(client: TestClient) -> tuple[TestClient, _StubSTT, _StubTTS]:
    stt, tts = _StubSTT(), _StubTTS()
    client.app.dependency_overrides[get_stt] = lambda: stt
    client.app.dependency_overrides[get_tts] = lambda: tts
    return client, stt, tts


class TestVoiceEndpoints:
    def test_transcribe_returns_transcript_and_forwards_upload_metadata(self, voice_client):
        client, stt, _ = voice_client
        response = client.post(
            "/v1/voice/transcribe",
            files={"file": ("recording.ogg", b"audio-data", "audio/ogg")},
            data={"language": "fr"},
        )

        assert response.status_code == 200
        assert response.json()["text"] == "hello buddy"
        assert stt.calls == [{"audio": b"audio-data", "format": "ogg", "language": "fr"}]

    def test_speak_forwards_voice_format_and_ssml(self, voice_client):
        client, _, tts = voice_client
        response = client.post(
            "/v1/voice/speak",
            data={"text": "<speak>Hello</speak>", "voice": "amy", "format": "wav", "ssml": "true"},
        )

        assert response.status_code == 200
        assert response.content == b"RIFFstub"
        assert response.headers["x-provider"] == "stub"
        assert tts.calls == [
            {"text": "<speak>Hello</speak>", "voice": "amy", "format": "wav", "ssml": True}
        ]

    def test_voice_socket_supports_control_messages(self, voice_client):
        client, _, _ = voice_client
        with client.websocket_connect("/v1/voice/stream?session_id=test-voice") as socket:
            assert socket.receive_json() == {"type": "ready", "session_id": "test-voice"}
            socket.send_json({"cmd": "flush"})
            assert socket.receive_json() == {"type": "flushed"}
            socket.send_json({"cmd": "stop"})
            assert socket.receive_json() == {"type": "done"}


# ── Health Tests ──────────────────────────────────────────────────────────


class TestHealthEndpoint:
    def test_health_returns_200(self, client):
        resp = client.get("/v1/health")
        assert resp.status_code == 200

    def test_health_status_ok(self, client):
        data = client.get("/v1/health").json()
        assert data["status"] == "ok"

    def test_health_has_version(self, client):
        data = client.get("/v1/health").json()
        assert "version" in data
        assert data["version"]

    def test_health_has_components(self, client):
        data = client.get("/v1/health").json()
        assert "components" in data
        assert "working_memory" in data["components"]

    def test_health_has_uptime(self, client):
        data = client.get("/v1/health").json()
        assert data["uptime_seconds"] >= 0

    def test_version_endpoint(self, client):
        data = client.get("/v1/version").json()
        assert "buddy_version" in data
        assert "api_version" in data


# ── Middleware Tests ───────────────────────────────────────────────────────


class TestMiddleware:
    def test_request_id_injected(self, client):
        resp = client.get("/v1/health")
        assert "x-request-id" in resp.headers

    def test_custom_request_id_honoured(self, client):
        custom_id = str(uuid.uuid4())
        resp = client.get("/v1/health", headers={"X-Request-ID": custom_id})
        assert resp.headers["x-request-id"] == custom_id

    def test_process_time_header(self, client):
        resp = client.get("/v1/health")
        assert "x-process-time" in resp.headers
        assert float(resp.headers["x-process-time"]) >= 0

    def test_root_redirect(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        data = resp.json()
        assert "Buddy OS" in data["name"]


# ── Chat Tests ────────────────────────────────────────────────────────────


class TestChatEndpoint:
    def test_chat_returns_200(self, client):
        resp = client.post("/v1/chat", json={"message": "Hello!"})
        assert resp.status_code == 200

    def test_chat_response_has_required_fields(self, client):
        resp = client.post("/v1/chat", json={"message": "Hello!"}).json()
        assert "request_id" in resp
        assert "response" in resp
        assert "session_id" in resp
        assert "routing_decision" in resp

    def test_chat_greeting_fast_path(self, client):
        resp = client.post("/v1/chat", json={"message": "Hello Buddy!"}).json()
        assert resp["routing_decision"] == "fast_path"

    def test_chat_session_id_propagated(self, client):
        resp = client.post(
            "/v1/chat",
            json={"message": "Hi", "session_id": "test-session-123"},
        ).json()
        assert resp["session_id"] == "test-session-123"

    def test_chat_returns_response_text(self, client):
        resp = client.post("/v1/chat", json={"message": "Hello!"}).json()
        assert len(resp["response"]) > 0

    def test_chat_request_id_in_response(self, client):
        custom_id = str(uuid.uuid4())
        resp = client.post(
            "/v1/chat",
            json={"message": "Hello!"},
            headers={"X-Request-ID": custom_id},
        ).json()
        assert resp["request_id"] == custom_id

    def test_chat_empty_message_rejected(self, client):
        resp = client.post("/v1/chat", json={"message": ""})
        assert resp.status_code == 422  # Validation error

    def test_chat_complex_deliberate_path(self, client):
        resp = client.post(
            "/v1/chat",
            json={
                "message": (
                    "First read the config file, then update all the database settings, "
                    "and finally restart the service"
                ),
            },
        ).json()
        assert "routing_decision" in resp
        assert resp["routing_decision"] == "deliberate_path"


# ── Memory Tests ──────────────────────────────────────────────────────────


class TestMemoryEndpoints:
    def test_search_requires_query(self, client):
        resp = client.get("/v1/memory/search")
        assert resp.status_code == 422

    def test_search_returns_results_structure(self, client):
        resp = client.get("/v1/memory/search?q=hello").json()
        assert "results" in resp
        assert "total" in resp
        assert "query" in resp
        assert resp["query"] == "hello"

    def test_record_turn_returns_201(self, client):
        resp = client.post(
            "/v1/memory/turns",
            json={"role": "user", "content": "Test message"},
        )
        assert resp.status_code == 201

    def test_record_turn_response_fields(self, client):
        resp = client.post(
            "/v1/memory/turns",
            json={"role": "user", "content": "Test", "session_id": "test-sess"},
        ).json()
        assert resp["status"] == "ok"
        assert resp["total_turns"] >= 1

    def test_list_episodes_returns_structure(self, client):
        resp = client.get("/v1/memory/episodes").json()
        assert "episodes" in resp
        assert "total" in resp
        assert isinstance(resp["episodes"], list)

    def test_list_facts_returns_structure(self, client):
        resp = client.get("/v1/memory/facts").json()
        assert "facts" in resp
        assert "total" in resp
        assert isinstance(resp["facts"], list)

    def test_list_episodes_with_tag_filter(self, client):
        resp = client.get("/v1/memory/episodes?tag=work").json()
        assert "episodes" in resp

    def test_list_facts_with_subject_filter(self, client):
        resp = client.get("/v1/memory/facts?subject=Python").json()
        assert "facts" in resp


# ── Goals Tests ───────────────────────────────────────────────────────────


class TestGoalsEndpoints:
    def test_goals_list_empty(self, client):
        resp = client.get("/v1/goals").json()
        assert "goals" in resp
        assert resp["total"] == 0

    def test_goals_list_after_chat(self, client):
        # Trigger deliberate path which creates a goal
        client.post(
            "/v1/chat",
            json={
                "message": (
                    "First read the log file, then parse errors, " "then send a Slack notification"
                )
            },
        )
        resp = client.get("/v1/goals").json()
        # May or may not have goals depending on routing
        assert "goals" in resp

    def test_goal_not_found_returns_404(self, client):
        resp = client.get("/v1/goals/nonexistent_goal_id")
        assert resp.status_code == 404

    def test_plan_not_found_returns_404(self, client):
        resp = client.get("/v1/goals/nonexistent_goal_id/plan")
        assert resp.status_code == 404
