"""
Root conftest.py — Shared pytest fixtures for the entire Buddy test suite.

Fixture scopes:
    session:     One instance shared across the entire test run (e.g., DB connection pool)
    module:      One instance per test file
    function:    One instance per test (default)

Markers (defined in pyproject.toml):
    unit:        Fast, no external dependencies
    integration: Requires running infrastructure (DB, Redis, Neo4j)
    e2e:         Full system tests
    chaos:       Fault injection tests
    slow:        Takes > 10 seconds
"""

from __future__ import annotations

import warnings

# LiteLLM 1.x uses Pydantic V1-style class-based config internally.
# This warning fires at import time (before pytest filterwarnings config applies),
# so we suppress it here in conftest.py which loads first.
warnings.filterwarnings(
    "ignore",
    category=DeprecationWarning,
    module="litellm.*",
)
# Also suppress the PydanticDeprecatedSince20 warning from litellm proxy types
try:
    import pydantic.warnings as _pw

    warnings.filterwarnings("ignore", category=_pw.PydanticDeprecatedSince20)
except (ImportError, AttributeError):
    pass

import pytest


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    """Use asyncio backend for all async tests."""
    return "asyncio"
