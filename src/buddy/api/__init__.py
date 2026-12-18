"""
Buddy API — HTTP/WebSocket interface layer.

Exposes Buddy's cognitive capabilities via FastAPI.

Endpoint summary:

  Chat:
    POST /v1/chat           — Synchronous completion (Router→Planner→LLM→Executor)
    POST /v1/chat/stream    — SSE streaming response
    POST /v1/chat/approve   — Resume plan after approval gate

  Memory:
    GET  /v1/memory/search  — Cross-memory unified search
    POST /v1/memory/turns   — Record a conversation turn
    GET  /v1/memory/episodes — List episodic memories
    GET  /v1/memory/facts   — List semantic facts

  Goals:
    GET  /v1/goals              — List all goals
    GET  /v1/goals/{id}         — Single goal detail
    GET  /v1/goals/{id}/plan    — Full plan with step breakdown

  Health:
    GET  /v1/health         — Liveness + component status
    GET  /v1/version        — Version info

Entry point::

    from buddy.api.app import create_app
    app = create_app()

References:
    - docs/api/README.md
    - Design Document §9: "Service Responsibilities — API Gateway"
"""
