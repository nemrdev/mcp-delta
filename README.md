# mcp-delta

[![PyPI version](https://img.shields.io/pypi/v/mcp-delta.svg)](https://pypi.org/project/mcp-delta/)
[![Python versions](https://img.shields.io/pypi/pyversions/mcp-delta.svg)](https://pypi.org/project/mcp-delta/)
[![CI](https://github.com/nemrdev/mcp-delta/actions/workflows/ci.yml/badge.svg)](https://github.com/nemrdev/mcp-delta/actions/workflows/ci.yml)
[![Typing: PEP 561](https://img.shields.io/badge/typing-PEP%20561-blue.svg)](https://peps.python.org/pep-0561/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/nemrdev/mcp-delta/blob/main/LICENSE)

Zero-dependency Python primitives for token-efficient AI agent and MCP tool responses.

Extracted from patterns used in multi-server operations tooling where repeatedly sending full JSON payloads wastes context window and triggers redundant backend polls.

## Installation

```bash
pip install mcp-delta
```

Or with `uv`:

```bash
uv add mcp-delta
```

Requires Python 3.10+. Zero external runtime dependencies.

## What's Inside

1. **Progressive disclosure & byte budgets (`mcp_delta.disclosure`)** — Project payloads into `minimal`, `summary`, or `detail` tiers and enforce a deterministic UTF-8 JSON byte limit with `_budget` truncation metadata.
2. **Cursor-based state diffing (`mcp_delta.cursor`)** — Return only `added`, `removed`, and `changed` keys since the agent's last cursor, with bounded per-scope history and safe `expired_cursor` fallback.
3. **Coalescing TTL cache (`mcp_delta.cache`)** — Thread-safe TTL cache with in-flight request coalescing (*singleflight*) so concurrent calls for the same key trigger a single backend load.

## Quickstart

```python
from mcp_delta import CoalescingCache, DeltaTracker, DetailLevel, apply_budget, project_fields

# 1. Progressive disclosure + byte budget
summary = project_fields(
    server_state,
    level=DetailLevel.SUMMARY,
    minimal_keys=("server", "status", "tps"),
    summary_keys=("mspt", "players_online", "recent_warnings"),
)
safe_payload = apply_budget(summary, max_bytes=800, next_detail=DetailLevel.DETAIL)

# 2. Cursor-based delta diffing
tracker = DeltaTracker(max_cursors_per_scope=64)
first = tracker.snapshot("smp-01", server_state)
delta = tracker.snapshot("smp-01", updated_state, cursor=first.cursor)

# 3. Thread-safe TTL cache with in-flight coalescing
cache = CoalescingCache(ttl_seconds=2.5)
snapshot = cache.get_or_load("smp-01", fetch_server_state)
```

## API Reference

| Module | Exports | Purpose |
| --- | --- | --- |
| `mcp_delta.disclosure` | `DetailLevel`, `ProgressiveEnvelope`, `project_fields`, `apply_budget` | Tiered field projection and deterministic UTF-8 JSON byte budgets |
| `mcp_delta.cursor` | `DeltaTracker`, `DeltaResult` | Thread-safe cursor-based diffing with bounded history and expiry fallback |
| `mcp_delta.cache` | `CoalescingCache`, `CacheStats` | Thread-safe TTL cache with in-flight singleflight request coalescing |

## Reproducible Synthetic Benchmark

Run:

```bash
PYTHONPATH=src python -m mcp_delta.benchmark
```

Measured output (synthetic multi-plugin server health payload; token estimate is `bytes / 4` and is not a model-specific tokenizer count):

| Mode | UTF-8 Bytes | Est. Tokens (~bytes/4) | Reduction vs Full |
| --- | ---: | ---: | ---: |
| Full payload | 1406 | 351.5 | 0.0% |
| Summary tier | 308 | 77.0 | 78.1% |
| Minimal tier | 121 | 30.2 | 91.4% |
| Delta (1 field changed) | 128 | 32.0 | 90.9% |
| Delta (no change) | 74 | 18.5 | 94.7% |

## Examples

- [`examples/demo_agent_loop.py`](https://github.com/nemrdev/mcp-delta/blob/main/examples/demo_agent_loop.py) — Zero-dependency runnable demo combining `CoalescingCache`, `DeltaTracker`, `DetailLevel`, and `apply_budget` across three polling turns:

  ```bash
  PYTHONPATH=src python examples/demo_agent_loop.py
  ```

- [`examples/fastmcp_server.py`](https://github.com/nemrdev/mcp-delta/blob/main/examples/fastmcp_server.py) — Drop-in `@mcp.tool()` example for the official Python `mcp` / `FastMCP` SDK (`mcp-delta` itself still has zero runtime dependencies).

## Development

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## Status & License

Early `0.1.1` alpha (experimental, no warranty). Licensed under the [MIT License](https://github.com/nemrdev/mcp-delta/blob/main/LICENSE).
