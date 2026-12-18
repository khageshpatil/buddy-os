"""
Buddy OS — Typed Configuration.

All runtime configuration flows through this module. Settings are loaded from
environment variables (with .env file support) and validated by Pydantic at
startup. No other module reads os.environ directly.

Usage::

    from buddy.config import get_settings

    settings = get_settings()
    print(settings.database_url)

Architecture Reference:
    - .env.example defines every available setting
    - Kernel Spec §3.1: "Phase 0 — Load configuration, validate environment"
"""

from __future__ import annotations

import enum
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, enum.Enum):
    """Deployment environment."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class LogLevel(str, enum.Enum):
    """Supported log levels."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class Settings(BaseSettings):
    """
    Master settings object.

    Values are loaded from environment variables. A ``.env`` file in the
    project root is read automatically in development. Every field maps
    to an environment variable — see ``.env.example`` for the full list.
    """

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ───────────────────────────────────────────────────────
    buddy_env: Environment = Environment.DEVELOPMENT
    buddy_log_level: LogLevel = LogLevel.DEBUG
    buddy_data_dir: Path = Path("./data")

    # ── API Server ────────────────────────────────────────────────────────
    buddy_api_host: str = "0.0.0.0"
    buddy_api_port: int = 8000
    buddy_api_secret_key: str = "CHANGE_ME_BEFORE_PRODUCTION"

    # ── PostgreSQL ────────────────────────────────────────────────────────
    database_url: str = "postgresql+asyncpg://buddy:buddy_password@localhost:5432/buddy_db"

    # ── Redis ─────────────────────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"

    # ── Neo4j ─────────────────────────────────────────────────────────────
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "buddy_password"

    # ── LLM Providers ────────────────────────────────────────────────────
    ollama_base_url: str = "http://localhost:11434"
    ollama_default_model: str = "llama3.2"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""

    # ── Embeddings ────────────────────────────────────────────────────────
    buddy_embedding_model: str = "nomic-embed-text"
    buddy_embedding_dimensions: int = 768

    # ── Kernel Configuration ──────────────────────────────────────────────
    buddy_kernel_max_concurrent_tasks: Annotated[int, Field(ge=1, le=100)] = 10
    buddy_kernel_context_switch_timeout_ms: Annotated[int, Field(ge=10, le=10000)] = 100
    buddy_kernel_checkpoint_interval_seconds: Annotated[int, Field(ge=10, le=3600)] = 300

    # ── Memory Configuration ──────────────────────────────────────────────
    buddy_working_memory_token_limit: Annotated[int, Field(ge=1000, le=128000)] = 8000
    buddy_episodic_retention_days: Annotated[int, Field(ge=1)] = 3650
    buddy_semantic_max_results: Annotated[int, Field(ge=1, le=100)] = 20

    @property
    def is_development(self) -> bool:
        """True when running in development mode."""
        return self.buddy_env == Environment.DEVELOPMENT

    @property
    def is_production(self) -> bool:
        """True when running in production mode."""
        return self.buddy_env == Environment.PRODUCTION


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return the cached settings singleton.

    Settings are loaded once and cached for the process lifetime.
    Call ``get_settings.cache_clear()`` in tests to reset.
    """
    return Settings()
