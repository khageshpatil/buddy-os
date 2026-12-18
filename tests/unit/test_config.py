"""Tests for buddy.config — Settings module."""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest

from buddy.config import Environment, LogLevel, Settings, get_settings


class TestSettings:
    """Tests for the Settings model."""

    def test_default_values(self):
        """Settings should have sensible defaults without any env vars."""
        s = Settings()
        assert s.buddy_env == Environment.DEVELOPMENT
        assert s.buddy_log_level == LogLevel.DEBUG
        assert s.buddy_api_port == 8000
        assert s.buddy_kernel_max_concurrent_tasks == 10

    def test_is_development(self):
        s = Settings(buddy_env=Environment.DEVELOPMENT)
        assert s.is_development is True
        assert s.is_production is False

    def test_is_production(self):
        s = Settings(buddy_env=Environment.PRODUCTION)
        assert s.is_production is True
        assert s.is_development is False

    def test_env_override(self):
        """Environment variables should override defaults."""
        with patch.dict(os.environ, {"BUDDY_API_PORT": "9000"}):
            s = Settings()
            assert s.buddy_api_port == 9000

    def test_kernel_config_validation(self):
        """Kernel config fields should enforce min/max bounds."""
        with pytest.raises(Exception):
            Settings(buddy_kernel_max_concurrent_tasks=0)
        with pytest.raises(Exception):
            Settings(buddy_kernel_max_concurrent_tasks=101)

    def test_memory_config_validation(self):
        """Memory config fields should enforce min bounds."""
        with pytest.raises(Exception):
            Settings(buddy_working_memory_token_limit=500)

    def test_data_dir_is_path(self):
        """data_dir should be a Path object."""
        s = Settings()
        assert hasattr(s.buddy_data_dir, "exists")


class TestGetSettings:
    """Tests for the get_settings singleton."""

    def setup_method(self):
        get_settings.cache_clear()

    def teardown_method(self):
        get_settings.cache_clear()

    def test_returns_settings(self):
        s = get_settings()
        assert isinstance(s, Settings)

    def test_is_cached(self):
        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2
