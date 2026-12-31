<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/nemrdev/mcp-delta/main/docs/assets/logo-dark.svg">
    <img src="https://raw.githubusercontent.com/nemrdev/mcp-delta/main/docs/assets/logo-light.svg" alt="mcp-delta" width="320">
  </picture>
</p>

<p align="center"><b>Stop MCP tools from resending unchanged JSON every turn. Zero-dependency stdio delta proxy, CLI, and Python primitives.</b></p>

<p align="center">
  <a href="https://pypi.org/project/mcp-delta/"><img src="https://img.shields.io/pypi/v/mcp-delta.svg" alt="PyPI version"></a>
  <a href="https://pypi.org/project/mcp-delta/"><img src="https://img.shields.io/pypi/pyversions/mcp-delta.svg" alt="Python versions"></a>
  <a href="https://github.com/nemrdev/mcp-delta/actions/workflows/ci.yml"><img src="https://github.com/nemrdev/mcp-delta/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://peps.python.org/pep-0561/"><img src="https://img.shields.io/badge/typing-PEP%20561-blue.svg" alt="Typing: PEP 561"></a>
  <img src="https://img.shields.io/badge/dependencies-0-brightgreen.svg" alt="Zero dependencies">
  <a href="https://github.com/nemrdev/mcp-delta/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License: MIT"></a>
</p>

---

## Wrap any MCP server in 10 seconds

No server code changes required. Put `mcp-delta wrap --` in front of any stdio MCP server in `.mcp.json` (Claude Code, Codex, Cursor, etc.):

```json
{
  "mcpServers": {
    "my-server": {
      "command": "mcp-delta",
      "args": ["wrap", "--max-bytes", "1200", "--stats", "--", "python", "server.py"]
    }
  }
}
```

When an agent polls the same tool with the same arguments:

- **Call 1 (full snapshot):** `1,406 B` (~351 est. tokens) — sent verbatim.
- **Call 2 (nothing changed):** `74 B` (~18 est. tokens) — **94.7% smaller**.
- **Call 3 (1 field changed):** `128 B` (~32 est. tokens) — **90.9% smaller**.

## Installation

```bash
pip install mcp-delta
```

Or run directly with `uv` / `uvx`:

```bash
uvx mcp-delta bench
```

Requires Python 3.10+. **Zero external runtime dependencies.**

## Honest Scope: What It Does / Does Not Do

**Does:**
- Diffs repeated MCP `tools/call` JSON responses per `(tool_name, canonical_arguments)`.
- Detects repeated identical plain-text responses and applies optional UTF-8 byte caps.
- Passes JSON-RPC errors, `isError: true`, non-`tools/call` messages, and malformed lines through **untouched**.
- Enforces a **strict no-inflation guard**: if a delta is not strictly smaller in UTF-8 bytes than the original, the original response is emitted verbatim.
- Lets you bypass mutating tools with `--exclude write_file,send_email` or target specific tools with `--only get_status`.

**Does NOT:**
- Shrink initial `tools/list` schema definitions (pair with a lazy-schema gateway if tool definitions are your bottleneck).
- Modify or buffer `stderr` from the wrapped server.
- Call any LLM or send telemetry anywhere — 100% local stdlib Python.

## CLI Usage

```bash
# Proxy any stdio MCP server and print byte savings on exit
mcp-delta wrap --max-bytes 1200 --exclude write_file --stats -- python server.py

# Diff two real JSON snapshots from your tool
mcp-delta diff before.json after.json --stats

# Project to a detail tier and cap UTF-8 byte size
mcp-delta budget snapshot.json --max-bytes 800 --detail summary --minimal-keys server,status,tps --summary-keys mspt,players_online

# Run the reproducible synthetic benchmark
mcp-delta bench
```

You can also invoke the CLI via `python -m mcp_delta ...`.

## Python Library Quickstart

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

# 3. Thread-safe TTL cache with in-flight coalescing (singleflight)
cache = CoalescingCache(ttl_seconds=2.5)
snapshot = cache.get_or_load("smp-01", fetch_server_state)
```

## API Reference

| Module | Exports | Purpose |
| --- | --- | --- |
| `mcp_delta.proxy` | `StdioDeltaProxy`, `ProxyStats` | Drop-in JSON-RPC stdio proxy with strict no-inflation guard |
| `mcp_delta.disclosure` | `DetailLevel`, `ProgressiveEnvelope`, `project_fields`, `apply_budget` | Tiered field projection and deterministic UTF-8 JSON byte budgets |
| `mcp_delta.cursor` | `DeltaTracker`, `DeltaResult` | Thread-safe cursor-based diffing with bounded history and expiry fallback |
| `mcp_delta.cache` | `CoalescingCache`, `CacheStats` | Thread-safe TTL cache with in-flight singleflight request coalescing |

## Agent Skill

Includes a ready-to-use cross-agent skill at [`skills/mcp-delta/SKILL.md`](https://github.com/nemrdev/mcp-delta/blob/main/skills/mcp-delta/SKILL.md) compatible with Claude Code, Codex, Cursor, and Antigravity.

## Reproducible Synthetic Benchmark

Run `mcp-delta bench` (synthetic multi-plugin server health payload; token estimate is `bytes / 4`, not a model-specific tokenizer count):

| Mode | UTF-8 Bytes | Est. Tokens (~bytes/4) | Reduction vs Full |
| --- | ---: | ---: | ---: |
| Full payload | 1406 | 351.5 | 0.0% |
| Summary tier | 308 | 77.0 | 78.1% |
| Minimal tier | 121 | 30.2 | 91.4% |
| Delta (1 field changed) | 128 | 32.0 | 90.9% |
| Delta (no change) | 74 | 18.5 | 94.7% |

## Examples

- [`examples/demo_agent_loop.py`](https://github.com/nemrdev/mcp-delta/blob/main/examples/demo_agent_loop.py) — Zero-dependency runnable demo combining `CoalescingCache`, `DeltaTracker`, `DetailLevel`, and `apply_budget` across three polling turns.
- [`examples/fastmcp_server.py`](https://github.com/nemrdev/mcp-delta/blob/main/examples/fastmcp_server.py) — Drop-in `@mcp.tool()` example for the official Python `mcp` / `FastMCP` SDK (`mcp-delta` itself still has zero runtime dependencies).

## Development

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## Status & License

Early `0.2.0` alpha (experimental, no warranty). Licensed under the [MIT License](https://github.com/nemrdev/mcp-delta/blob/main/LICENSE).
