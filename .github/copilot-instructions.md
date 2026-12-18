# OmniRoute Copilot Instructions

Use this workspace guidance when working on OmniRoute-related prompts, code, docs, or UI.

## Product Context

OmniRoute is a free and open-source AI gateway focused on one endpoint for many coding tools and providers.

- Core promise: one endpoint, automatic fallback, and no downtime when providers fail.
- Base API: `http://localhost:20128/v1`
- Dashboard: `http://localhost:20128/dashboard`
- Primary positioning: local-first, self-hostable, private, honest about quotas and costs.
- Key capabilities: provider routing, compression, resilience layers, MCP server, A2A server, dashboard, and tool/agent compatibility.

## What To Emphasize

- Prefer concrete product language: routing, fallback, quotas, compression, memory, guardrails, protocols, and dashboard.
- Treat `auto` as the default modeling mode when describing or implementing routing behavior.
- Preserve the “Never Stop Coding.” tone when writing marketing or product copy.
- Keep the experience fast, practical, and technical rather than generic or fluffy.

## Implementation Priorities

- Keep OpenAI-compatible client workflows simple: point tools at `/v1` and use the dashboard key.
- Prefer resilience at the smallest failure scope: provider, connection, then model.
- Maintain compatibility with coding tools and agent frameworks such as MCP and A2A.
- Preserve local and free-tier first setup paths whenever possible.

## Writing Style

- Be direct, product-specific, and precise.
- When comparing features, state the actual tradeoff instead of overstating claims.
- When generating UI or documentation, make the gateway feel production-grade, technical, and trustworthy.
