# ============================================================================
# Buddy OS — Makefile
# ============================================================================
# One-command interface for all development tasks.
# Run `make help` to see available targets.
# ============================================================================

.DEFAULT_GOAL := help
SHELL := /bin/bash

# ── Variables ──────────────────────────────────────────────────────────────
PYTHON       := python3
PIP          := pip
VENV         := .venv
SRC          := src/buddy
TESTS        := tests
DOCKER_COMP  := docker compose -f docker/docker-compose.yml

# Colors
CYAN  := \033[36m
GREEN := \033[32m
RESET := \033[0m

# ============================================================================
# HELP
# ============================================================================

.PHONY: help
help: ## Show this help message
	@echo ""
	@echo "  $(CYAN)Buddy OS$(RESET) — Development Commands"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  $(GREEN)%-20s$(RESET) %s\n", $$1, $$2}'
	@echo ""

# ============================================================================
# SETUP
# ============================================================================

.PHONY: setup
setup: ## Set up the complete development environment
	@echo "$(CYAN)Setting up development environment...$(RESET)"
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade pip
	$(VENV)/bin/pip install -e ".[all]"
	$(VENV)/bin/pre-commit install
	@echo "$(GREEN)✓ Development environment ready$(RESET)"
	@echo ""
	@echo "  Activate: source $(VENV)/bin/activate"
	@echo "  Run:      make dev"

.PHONY: setup-windows
setup-windows: ## Set up development environment on Windows
	@echo "Setting up development environment..."
	$(PYTHON) -m venv $(VENV)
	$(VENV)\Scripts\pip install --upgrade pip
	$(VENV)\Scripts\pip install -e ".[all]"
	$(VENV)\Scripts\pre-commit install
	@echo "Development environment ready"
	@echo "Activate: $(VENV)\Scripts\activate"

# ============================================================================
# DEVELOPMENT
# ============================================================================

.PHONY: dev
dev: ## Start Buddy in development mode
	$(VENV)/bin/uvicorn buddy.api.app:create_app --factory --reload --host 0.0.0.0 --port 8000

.PHONY: run
run: ## Start Buddy in production mode
	$(VENV)/bin/uvicorn buddy.api.app:create_app --factory --host 0.0.0.0 --port 8000

.PHONY: cli
cli: ## Start Buddy CLI
	$(VENV)/bin/buddy chat

# ============================================================================
# CODE QUALITY
# ============================================================================

.PHONY: lint
lint: ## Run all linters
	$(VENV)/bin/ruff check $(SRC) $(TESTS)
	$(VENV)/bin/ruff format --check $(SRC) $(TESTS)

.PHONY: format
format: ## Auto-format code
	$(VENV)/bin/ruff check --fix $(SRC) $(TESTS)
	$(VENV)/bin/ruff format $(SRC) $(TESTS)

.PHONY: typecheck
typecheck: ## Run type checking
	$(VENV)/bin/mypy $(SRC)

.PHONY: quality
quality: lint typecheck ## Run all quality checks

# ============================================================================
# TESTING
# ============================================================================

.PHONY: test
test: ## Run all tests
	$(VENV)/bin/pytest $(TESTS)

.PHONY: test-unit
test-unit: ## Run unit tests only
	$(VENV)/bin/pytest $(TESTS)/unit -m "unit"

.PHONY: test-integration
test-integration: ## Run integration tests (requires infrastructure)
	$(VENV)/bin/pytest $(TESTS)/integration -m "integration"

.PHONY: test-e2e
test-e2e: ## Run end-to-end tests
	$(VENV)/bin/pytest $(TESTS)/e2e -m "e2e"

.PHONY: test-chaos
test-chaos: ## Run chaos tests
	$(VENV)/bin/pytest $(TESTS)/chaos -m "chaos"

.PHONY: test-coverage
test-coverage: ## Run tests with coverage report
	$(VENV)/bin/pytest --cov=$(SRC) --cov-report=html --cov-report=term-missing $(TESTS)
	@echo "$(GREEN)Coverage report: htmlcov/index.html$(RESET)"

.PHONY: test-fast
test-fast: ## Run tests in parallel (faster)
	$(VENV)/bin/pytest -n auto $(TESTS)/unit

# ============================================================================
# INFRASTRUCTURE
# ============================================================================

.PHONY: infra-up
infra-up: ## Start infrastructure services (PostgreSQL, Redis, Neo4j)
	$(DOCKER_COMP) up -d
	@echo "$(GREEN)✓ Infrastructure running$(RESET)"

.PHONY: infra-down
infra-down: ## Stop infrastructure services
	$(DOCKER_COMP) down

.PHONY: infra-reset
infra-reset: ## Stop and remove all infrastructure data
	$(DOCKER_COMP) down -v
	@echo "$(GREEN)✓ Infrastructure reset$(RESET)"

.PHONY: infra-logs
infra-logs: ## Show infrastructure logs
	$(DOCKER_COMP) logs -f

# ============================================================================
# DATABASE
# ============================================================================

.PHONY: db-migrate
db-migrate: ## Run database migrations
	$(VENV)/bin/alembic upgrade head

.PHONY: db-rollback
db-rollback: ## Rollback last database migration
	$(VENV)/bin/alembic downgrade -1

.PHONY: db-revision
db-revision: ## Create a new database migration
	@read -p "Migration message: " msg; \
	$(VENV)/bin/alembic revision --autogenerate -m "$$msg"

# ============================================================================
# DOCUMENTATION
# ============================================================================

.PHONY: docs
docs: ## Build documentation
	$(VENV)/bin/mkdocs build

.PHONY: docs-serve
docs-serve: ## Serve documentation locally
	$(VENV)/bin/mkdocs serve

# ============================================================================
# RELEASE
# ============================================================================

.PHONY: build
build: ## Build distribution packages
	$(VENV)/bin/python -m build

.PHONY: clean
clean: ## Clean build artifacts
	rm -rf build dist *.egg-info
	rm -rf .pytest_cache .mypy_cache .ruff_cache
	rm -rf htmlcov .coverage
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	@echo "$(GREEN)✓ Cleaned$(RESET)"
