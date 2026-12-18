# Developer Guide: Getting Started

This guide walks through setting up a complete Buddy OS development environment from scratch.

## Prerequisites

| Tool | Minimum Version | Purpose |
|---|---|---|
| Python | 3.12 | Core runtime |
| Docker | 24.x | Infrastructure services |
| Docker Compose | v2.x | Multi-container setup |
| Git | 2.40+ | Version control |
| Make | 4.x | Task runner |
| Node.js | 20+ | Desktop app (optional) |

## Step 1: Clone the Repository

```bash
git clone https://github.com/khageshpatil/buddy-os.git
cd buddy-os
```

## Step 2: Set Up the Python Environment

```bash
make setup
```

This will:
1. Create a `.venv` virtual environment
2. Install all Python dependencies (including dev extras)
3. Install pre-commit hooks

Activate your environment:

```bash
# macOS / Linux
source .venv/bin/activate

# Windows
.venv\Scripts\activate
```

## Step 3: Configure Environment Variables

```bash
cp .env.example .env
```

Edit `.env` and at minimum set:
- `OLLAMA_DEFAULT_MODEL` if using a local LLM
- `DATABASE_URL` if your Postgres port differs

## Step 4: Start Infrastructure Services

```bash
make infra-up
```

This starts PostgreSQL (with pgvector), Redis, and Neo4j via Docker Compose.

Check they are healthy:

```bash
docker compose -f docker/docker-compose.yml ps
```

## Step 5: Run Database Migrations

```bash
make db-migrate
```

## Step 6: Verify Your Setup

```bash
make test-unit
```

All unit tests should pass without requiring any external services.

## Step 7: Start Buddy (Development Mode)

```bash
make dev
```

Buddy's API will be available at `http://localhost:8000`.
Documentation at `http://localhost:8000/docs`.

## Using Dev Containers (Alternative)

If you use VS Code, install the [Dev Containers extension](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers) and click **"Reopen in Container"**. Everything is preconfigured.

## Common Commands

| Command | Description |
|---|---|
| `make dev` | Start API in dev mode with hot reload |
| `make test` | Run all tests |
| `make test-unit` | Run unit tests (fast, no infra needed) |
| `make lint` | Run Ruff linter |
| `make format` | Auto-fix code formatting |
| `make typecheck` | Run MyPy type checker |
| `make infra-up` | Start Docker infrastructure |
| `make infra-down` | Stop Docker infrastructure |
| `make docs-serve` | Serve documentation locally |
