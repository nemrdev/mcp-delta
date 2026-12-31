"""Drop-in FastMCP / official MCP Python SDK example using mcp-delta.

Requires the optional `mcp` package (`pip install mcp`) only when running
this example directly; `mcp-delta` itself has zero runtime dependencies.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP  # type: ignore[import-not-found]

from mcp_delta import CoalescingCache, DeltaTracker, DetailLevel, apply_budget, project_fields

mcp = FastMCP("server-status")
_cache = CoalescingCache(ttl_seconds=2.5)
_tracker = DeltaTracker(max_cursors_per_scope=64)


def _fetch_server_snapshot(server_id: str) -> dict[str, Any]:
    """Replace with your real API, database, or telemetry read."""
    return {
        "server": server_id,
        "status": "healthy",
        "tps": 20.0,
        "mspt": 14.2,
        "players_online": 12,
        "recent_warnings": [],
        "plugins": ["LuckPerms", "ViaVersion", "EssentialsX"],
    }


@mcp.tool()
def inspect_server(
    server_id: str,
    detail: str = "summary",
    cursor: str | None = None,
    max_bytes: int = 800,
) -> dict[str, Any]:
    """Inspect a server with coalescing TTL caching, cursor diffs, and byte budgets."""
    state = _cache.get_or_load(server_id, lambda: _fetch_server_snapshot(server_id))
    delta = _tracker.snapshot(server_id, state, cursor=cursor)

    if cursor is not None and not delta.expired_cursor:
        return apply_budget(delta.to_dict(), max_bytes=max_bytes)

    projected = project_fields(
        state,
        level=DetailLevel(detail),
        minimal_keys=("server", "status", "tps"),
        summary_keys=("mspt", "players_online", "recent_warnings"),
    )
    projected["cursor"] = delta.cursor
    if delta.expired_cursor:
        projected["expired_cursor"] = True
    return apply_budget(projected, max_bytes=max_bytes, next_detail=DetailLevel.DETAIL)


if __name__ == "__main__":
    mcp.run()
