---
name: mcp-delta
description: Shrink repeated MCP tool responses using mcp-delta's zero-dependency stdio delta proxy, CLI diff/budget tools, and Python library primitives. Use when an MCP server wastes context window on repeated JSON polling or oversized responses.
---

# mcp-delta

Use `mcp-delta` when an AI coding agent (Claude Code, Codex, Cursor, Antigravity) loses context budget to repeated or oversized MCP `tools/call` responses.

## 1. Zero-Code Setup (Wrap Any Stdio MCP Server)

Install once or run via `uvx`:

```bash
pip install mcp-delta
# or run without installing:
uvx mcp-delta bench
```

Prefix any stdio MCP server command in `.mcp.json` / agent config with `mcp-delta wrap --`:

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

### Safety Rules
- **Exclude mutating or non-idempotent tools** whose exact full response must always be shown verbatim using `--exclude write_file,run_command,send_email`.
- `mcp-delta` automatically passes through JSON-RPC errors, `isError: true` results, and malformed JSON untouched.
- Strict no-inflation guard: if a delta payload is not strictly smaller in UTF-8 bytes than the original, the original response is sent verbatim.

## 2. Measure Before Optimizing

Verify real savings on two JSON snapshots from your tool:

```bash
mcp-delta diff before.json after.json --stats
mcp-delta budget snapshot.json --max-bytes 800 --detail summary --minimal-keys id,status --summary-keys message,count
mcp-delta bench
```

## 3. Embed Directly in Python MCP Servers

```python
from mcp_delta import CoalescingCache, DeltaTracker, DetailLevel, apply_budget, project_fields
```

See `examples/fastmcp_server.py` for a drop-in `@mcp.tool()` integration.

## Scope & Honest Limits
- Shrinks repeated `tools/call` responses and enforces UTF-8 JSON byte caps.
- Does **not** shrink initial `tools/list` schema definitions (pair with lazy schema gateways if needed).
- Zero external runtime dependencies; requires Python 3.10+.
