"""mcp-delta: Token-efficient response primitives and stdio proxy for MCP tools.

Provides zero-dependency stdlib primitives:
1. Progressive disclosure & deterministic UTF-8 JSON byte budgets (`disclosure`).
2. Cursor-based state diffing (`cursor`).
3. Thread-safe TTL caching with in-flight request coalescing (`cache`).
4. Drop-in JSON-RPC stdio delta proxy (`proxy`) and CLI (`cli`).
"""

from .cache import CacheStats, CoalescingCache
from .cursor import DeltaResult, DeltaTracker
from .disclosure import DetailLevel, ProgressiveEnvelope, apply_budget, project_fields
from .proxy import ProxyStats, StdioDeltaProxy

__all__ = [
    "CacheStats",
    "CoalescingCache",
    "DeltaResult",
    "DeltaTracker",
    "DetailLevel",
    "ProgressiveEnvelope",
    "ProxyStats",
    "StdioDeltaProxy",
    "apply_budget",
    "project_fields",
]

__version__ = "0.2.0"
