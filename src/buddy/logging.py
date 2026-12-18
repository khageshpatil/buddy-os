"""
Buddy OS — Structured Logging.

Configures ``structlog`` for the entire application. All log output is
structured JSON in production and colorized key=value pairs in development.

Every log entry automatically includes:
- timestamp (ISO 8601)
- log_level
- module / function / line number
- trace_id (when present in context)
- event_id (when present in context)

Usage::

    from buddy.logging import get_logger

    log = get_logger(__name__)
    log.info("kernel.booting", phase=1, module_count=5)

Architecture Reference:
    - Kernel Spec §14: "Observability Model"
    - Kernel Principle K5: "Observable by Default"
"""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog

from buddy.config import LogLevel, get_settings

# Track whether logging has been configured to avoid double-init
_configured = False


def configure_logging(
    *,
    log_level: LogLevel | None = None,
    force_json: bool = False,
) -> None:
    """
    Configure structlog and stdlib logging for the entire process.

    This should be called once at application startup. Subsequent calls
    are no-ops unless ``_configured`` is reset (useful in tests).

    Args:
        log_level: Override the log level from settings.
        force_json: Force JSON output even in development.
    """
    global _configured
    if _configured:
        return

    settings = get_settings()
    level_name = (log_level or settings.buddy_log_level).value
    level = getattr(logging, level_name)
    use_json = force_json or settings.is_production

    # Shared processors for both structlog and stdlib
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]

    if use_json:
        renderer: structlog.types.Processor = structlog.processors.JSONRenderer()
    else:
        # structlog 25 renamed pad_event to pad_event_to; support both.
        import inspect

        pad = (
            "pad_event_to"
            if "pad_event_to" in inspect.signature(structlog.dev.ConsoleRenderer).parameters
            else "pad_event"
        )
        renderer = structlog.dev.ConsoleRenderer(colors=True, **{pad: 40})

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.processors.format_exc_info,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Configure stdlib logging to use structlog's formatter
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
        foreign_pre_chain=shared_processors,
    )

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)

    # Suppress noisy third-party loggers
    for noisy in ("httpx", "httpcore", "uvicorn.access", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _configured = True


def reset_logging() -> None:
    """Reset logging configuration. Used in tests."""
    global _configured
    _configured = False
    structlog.reset_defaults()


def get_logger(name: str | None = None, **initial_context: Any) -> structlog.stdlib.BoundLogger:
    """
    Get a structured logger instance.

    Args:
        name: Logger name (typically ``__name__``).
        **initial_context: Key-value pairs bound to every log entry from this logger.

    Returns:
        A structlog BoundLogger that writes structured output.
    """
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name, **initial_context)
    return logger
