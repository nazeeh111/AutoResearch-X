"""AutoResearch-X. Python entry points mirror the CLI."""

from .audit import replay, trace
from .study import run
from .verify import recompute

__all__ = ["run", "replay", "trace", "recompute"]
