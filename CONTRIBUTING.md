# Contributing to Buddy OS

Thank you for your interest in contributing to Buddy! This document provides guidelines and instructions for contributing.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Workflow](#development-workflow)
- [Coding Standards](#coding-standards)
- [Commit Conventions](#commit-conventions)
- [Pull Request Process](#pull-request-process)
- [Issue Guidelines](#issue-guidelines)
- [Architecture](#architecture)
- [Testing](#testing)
- [Documentation](#documentation)
- [Community](#community)

---

## Code of Conduct

By participating in this project, you agree to abide by our [Code of Conduct](CODE_OF_CONDUCT.md). Please read it before contributing.

---

## Getting Started

### Prerequisites

- **Python 3.12+** — Core runtime
- **Docker & Docker Compose** — Infrastructure services
- **Git** — Version control
- **Make** — Task runner
- **Node.js 20+** — Desktop app (Tauri, optional for core work)

### Setting Up Your Development Environment

```bash
# 1. Fork the repository on GitHub

# 2. Clone your fork
git clone https://github.com/<your-username>/buddy-os.git
cd buddy-os

# 3. Add the upstream remote
git remote add upstream https://github.com/khageshpatil/buddy-os.git

# 4. Set up the development environment
make setup

# 5. Start infrastructure services
make infra-up

# 6. Run tests to verify your setup
make test

# 7. Start Buddy in development mode
make dev
```

### Using Dev Containers (Recommended)

If you use VS Code, open the project and click "Reopen in Container" when prompted. This provides a fully configured development environment with all dependencies pre-installed.

---

## Development Workflow

### Branch Strategy

We use a **trunk-based development** model:

- `main` — Stable, always releasable. Protected branch.
- `feature/<name>` — Feature branches, branched from `main`
- `fix/<name>` — Bug fix branches
- `docs/<name>` — Documentation changes
- `refactor/<name>` — Refactoring without behavior change
- `rfc/<name>` — Branches for RFC implementations

### Creating a Branch

```bash
# Sync with upstream
git fetch upstream
git checkout main
git merge upstream/main

# Create your branch
git checkout -b feature/my-feature
```

### Keeping Your Branch Updated

```bash
git fetch upstream
git rebase upstream/main
```

---

## Coding Standards

### Python

- **Style:** [Ruff](https://docs.astral.sh/ruff/) for linting and formatting (replaces Black + isort + flake8)
- **Type Hints:** Required for all public functions and module-level variables
- **Docstrings:** Google-style docstrings for all public classes and functions
- **Naming:** `snake_case` for functions/variables, `PascalCase` for classes, `UPPER_SNAKE_CASE` for constants

### Code Quality

```bash
# Run all quality checks
make lint

# Auto-fix formatting issues
make format

# Run type checking
make typecheck
```

### Pre-commit Hooks

Pre-commit hooks run automatically on every commit:

```bash
# Install hooks (done automatically by `make setup`)
pre-commit install
```

---

## Commit Conventions

We use [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <description>

[optional body]

[optional footer(s)]
```

### Types

| Type | Description |
|---|---|
| `feat` | New feature |
| `fix` | Bug fix |
| `docs` | Documentation only |
| `style` | Code style (formatting, no logic change) |
| `refactor` | Code change that neither fixes a bug nor adds a feature |
| `perf` | Performance improvement |
| `test` | Adding or updating tests |
| `build` | Build system or external dependencies |
| `ci` | CI/CD configuration |
| `chore` | Other changes that don't modify src or test files |

### Scopes

| Scope | Area |
|---|---|
| `kernel` | Runtime kernel |
| `cognitive` | Cognitive modules |
| `memory` | Memory subsystem |
| `events` | Event bus |
| `plugins` | Plugin runtime |
| `api` | FastAPI endpoints |
| `voice` | Voice pipeline |
| `desktop` | Tauri desktop app |
| `docs` | Documentation |
| `ci` | CI/CD |

### Examples

```
feat(kernel): implement event bus with priority queues
fix(memory): resolve race condition in episodic write
docs(api): add WebSocket API documentation
test(cognitive): add unit tests for cognitive router
refactor(events): extract event serialization to separate module
```

---

## Pull Request Process

### Before Submitting

1. **Tests pass:** `make test`
2. **Linting passes:** `make lint`
3. **Type checking passes:** `make typecheck`
4. **Documentation updated:** If your change affects public APIs or behavior
5. **Changelog updated:** Add an entry under `[Unreleased]` in `CHANGELOG.md`

### PR Guidelines

- **One concern per PR.** Don't mix features, fixes, and refactoring.
- **Write a clear description.** Explain WHAT changed and WHY.
- **Reference issues.** Use `Closes #123` or `Related to #456`.
- **Keep PRs small.** Under 400 lines of changed code is ideal. Split large changes.
- **Add tests.** Every new feature and bug fix should include tests.
- **Update documentation.** If behavior changes, docs must change too.

### Review Process

1. At least **one approving review** from a maintainer
2. All CI checks pass
3. No unresolved review comments
4. Squash-merge into `main`

---

## Issue Guidelines

### Bug Reports

Use the [Bug Report template](.github/ISSUE_TEMPLATE/bug_report.yml). Include:

- Steps to reproduce
- Expected behavior
- Actual behavior
- Environment details
- Logs/screenshots

### Feature Requests

Use the [Feature Request template](.github/ISSUE_TEMPLATE/feature_request.yml). Include:

- Problem description
- Proposed solution
- Alternatives considered

### RFCs

For significant architectural changes, submit an [RFC](.github/ISSUE_TEMPLATE/rfc.yml). RFCs are discussed publicly before implementation begins.

---

## Architecture

Before contributing, read the architecture documents:

- [Architecture Design Document](docs/architecture/design-document.md)
- [Cognitive Architecture](docs/architecture/cognitive-architecture.md)
- [Kernel Specification](docs/architecture/kernel-specification.md)

### Key Principles

1. **Modules communicate only through the Event Bus** — No direct references
2. **Every module implements the KernelModule interface** — Lifecycle, health, checkpoint
3. **All state is managed by the State Manager** — No module-local persistent state
4. **MCP for all tools** — Every integration is an MCP server
5. **Tests for everything** — No feature ships without tests

---

## Testing

```bash
# Run all tests
make test

# Run specific test suites
make test-unit
make test-integration
make test-e2e

# Run tests with coverage
make test-coverage

# Run a specific test file
pytest tests/unit/kernel/test_scheduler.py

# Run a specific test
pytest tests/unit/kernel/test_scheduler.py::test_priority_ordering
```

### Coverage Requirements

| Component | Minimum Coverage |
|---|---|
| `kernel/` | 90% |
| `cognitive/` | 85% |
| `memory/` | 85% |
| `events/` | 90% |
| `api/` | 80% |
| Overall | 85% |

---

## Documentation

- **Code comments:** Explain WHY, not WHAT
- **Docstrings:** Google-style, required for all public APIs
- **ADRs:** For architectural decisions, add to `docs/adr/`
- **RFCs:** For major proposals, use the RFC process
- **README updates:** Keep README in sync with capabilities

---

## Community

- **GitHub Issues** — Bug reports and feature requests
- **GitHub Discussions** — Questions, ideas, and general discussion
- **Pull Requests** — Code contributions

### Recognition

All contributors are recognized in our [Contributors list](https://github.com/khageshpatil/buddy-os/graphs/contributors). Significant contributors may be invited to become maintainers.

---

## License

By contributing to Buddy OS, you agree that your contributions will be licensed under the [Apache License 2.0](LICENSE).

---

Thank you for helping build the future of personal AI. 🤖
