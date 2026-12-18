"""
Buddy OS — An open-source AI Operating System.

Buddy is a persistent, local-first, voice-first AI Operating System.
It is not a chatbot. It combines a runtime kernel, cognitive engine,
long-term memory, MCP plugin ecosystem, and voice pipeline into a
single, extensible platform.

Architecture Documents:
    - docs/architecture/design-document.md
    - docs/architecture/cognitive-architecture.md
    - docs/architecture/kernel-specification.md
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("buddy-os")
except PackageNotFoundError:
    __version__ = "0.0.0-dev"

__all__ = ["__version__"]
