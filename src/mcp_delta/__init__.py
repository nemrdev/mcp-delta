"""mcp-delta: Token-efficient response primitives for AI agent & MCP servers.

Provides three zero-dependency stdlib primitives:
1. Progressive disclosure & deterministic UTF-8 JSON byte budgets (`disclosure`).
2. Cursor-based state diffing (`cursor`).
3. Thread-safe TTL caching with in-flight request coalescing (`cache`).
"""

from .cache import CacheStats, CoalescingCache
from .cursor import DeltaResult, DeltaTracker
from .disclosure import DetailLevel, ProgressiveEnvelope, apply_budget, project_fields

__all__ = [
    "CacheStats",
    "CoalescingCache",
    "DeltaResult",
    "DeltaTracker",
    "DetailLevel",
    "ProgressiveEnvelope",
    "apply_budget",
    "project_fields",
]

__version__ = "0.1.0"
