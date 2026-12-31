"""Zero-dependency demo showing CoalescingCache, DeltaTracker, and budgets.

Run from the repository root:
    PYTHONPATH=src python examples/demo_agent_loop.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# Allow running directly without installing the package first.
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from mcp_delta import CoalescingCache, DeltaTracker, DetailLevel, apply_budget, project_fields


def _byte_size(payload: dict[str, Any]) -> int:
    return len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def main() -> None:
    cache = CoalescingCache(ttl_seconds=2.5)
    tracker = DeltaTracker(max_cursors_per_scope=32)

    snapshots = [
        {
            "server": "smp-01",
            "status": "healthy",
            "tps": 20.0,
            "mspt": 18.4,
            "players_online": 14,
            "recent_warnings": [],
            "plugins": [
                {"name": "LuckPerms", "version": "5.4.150", "enabled": True},
                {"name": "ViaVersion", "version": "5.2.0", "enabled": True},
                {"name": "EssentialsX", "version": "2.21.0", "enabled": True},
            ],
            "memory": {"used_mb": 4120, "max_mb": 8192},
        },
        {
            "server": "smp-01",
            "status": "healthy",
            "tps": 20.0,
            "mspt": 18.4,
            "players_online": 14,
            "recent_warnings": [],
            "plugins": [
                {"name": "LuckPerms", "version": "5.4.150", "enabled": True},
                {"name": "ViaVersion", "version": "5.2.0", "enabled": True},
                {"name": "EssentialsX", "version": "2.21.0", "enabled": True},
            ],
            "memory": {"used_mb": 4120, "max_mb": 8192},
        },
        {
            "server": "smp-01",
            "status": "healthy",
            "tps": 20.0,
            "mspt": 22.8,
            "players_online": 15,
            "recent_warnings": [],
            "plugins": [
                {"name": "LuckPerms", "version": "5.4.150", "enabled": True},
                {"name": "ViaVersion", "version": "5.2.0", "enabled": True},
                {"name": "EssentialsX", "version": "2.21.0", "enabled": True},
            ],
            "memory": {"used_mb": 4120, "max_mb": 8192},
        },
    ]

    full_bytes = _byte_size(snapshots[0])
    cursor: str | None = None

    for turn, raw in enumerate(snapshots, start=1):
        # Cache coalesces concurrent polls within the TTL window.
        state = cache.get_or_load(f"smp-01:turn-{turn}", lambda s=raw: s)

        if turn == 1:
            # First turn: progressive disclosure + deterministic byte budget.
            projected = project_fields(
                state,
                level=DetailLevel.SUMMARY,
                minimal_keys=("server", "status", "tps"),
                summary_keys=("mspt", "players_online", "recent_warnings"),
            )
            response = apply_budget(projected, max_bytes=300, next_detail=DetailLevel.DETAIL)
            delta = tracker.snapshot("smp-01", state)
            cursor = delta.cursor
            response["cursor"] = cursor
        else:
            # Follow-up turns: send only fields changed since the previous cursor.
            delta = tracker.snapshot("smp-01", state, cursor=cursor)
            cursor = delta.cursor
            response = apply_budget(delta.to_dict(), max_bytes=400)

        size = _byte_size(response)
        reduction = (1.0 - (size / full_bytes)) * 100.0
        print(f"Turn {turn}: {size} bytes (full={full_bytes} bytes, {reduction:.1f}% smaller)")
        print(" ", json.dumps(response, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
