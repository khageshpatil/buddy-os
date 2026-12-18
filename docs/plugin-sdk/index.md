# Plugin SDK

Buddy's plugin system is built on the [Model Context Protocol (MCP)](https://modelcontextprotocol.io/).

Every external tool integration — file system, GitHub, calendar, smart home, browser — is implemented as an MCP server. This means:

1. Buddy can integrate ANY MCP-compatible tool immediately
2. Plugin authors can use ANY language (Python, TypeScript, Rust, etc.)
3. Plugins run in separate processes with enforced resource limits

## Quick Start: Building Your First Plugin

*Coming in Milestone 5 — Plugin SDK implementation.*

Until then, see the [Architecture Design Document](../architecture/design-document.md) for the plugin runtime design.

## Built-in Plugins

| Plugin | Description | Status |
|---|---|---|
| `buddy-filesystem` | Local file read/write | Planned (M5) |
| `buddy-github` | GitHub API integration | Planned (M5) |
| `buddy-system` | Safe OS commands | Planned (M5) |
