"""Reproducible synthetic benchmark comparing full, tiered, and delta payloads."""

from __future__ import annotations

import json
from typing import Any

from .cursor import DeltaTracker
from .disclosure import DetailLevel, project_fields


def _sample_state() -> dict[str, Any]:
    return {
        "server": "smp-01",
        "status": "running",
        "tps": 19.8,
        "mspt": 22.4,
        "players_online": 14,
        "max_players": 60,
        "uptime_seconds": 172845,
        "memory": {"used_mb": 3420, "allocated_mb": 6144, "max_mb": 8192},
        "plugins": [
            {"name": f"Plugin{i:02d}", "version": "1.4.2", "enabled": True}
            for i in range(18)
        ],
        "worlds": [
            {"name": "world", "chunks": 412, "entities": 635},
            {"name": "world_nether", "chunks": 128, "entities": 204},
            {"name": "world_the_end", "chunks": 64, "entities": 81},
        ],
        "recent_warnings": [
            "Chunk generation took 41ms at (128, -64)",
            "Backup snapshot completed in 3.2s",
        ],
    }


def _bytes(obj: Any) -> int:
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def run_benchmark() -> list[dict[str, Any]]:
    """Return measured UTF-8 byte sizes and estimated tokens (bytes / 4)."""
    state = _sample_state()
    minimal_keys = ("server", "status", "tps", "players_online")
    summary_keys = ("mspt", "max_players", "memory", "recent_warnings")

    full_bytes = _bytes(state)
    summary_payload = project_fields(
        state,
        level=DetailLevel.SUMMARY,
        minimal_keys=minimal_keys,
        summary_keys=summary_keys,
    )
    minimal_payload = project_fields(
        state,
        level=DetailLevel.MINIMAL,
        minimal_keys=minimal_keys,
        summary_keys=summary_keys,
    )

    tracker = DeltaTracker()
    initial = tracker.snapshot("smp-01", state)
    unchanged = tracker.snapshot("smp-01", state, cursor=initial.cursor).to_dict()

    updated_state = dict(state)
    updated_state["players_online"] = 15
    one_change = tracker.snapshot("smp-01", updated_state, cursor=initial.cursor).to_dict()

    rows = [
        ("Full payload", full_bytes),
        ("Summary tier", _bytes(summary_payload)),
        ("Minimal tier", _bytes(minimal_payload)),
        ("Delta (1 field changed)", _bytes(one_change)),
        ("Delta (no change)", _bytes(unchanged)),
    ]

    results: list[dict[str, Any]] = []
    for label, size in rows:
        saving = ((full_bytes - size) / full_bytes) * 100.0
        results.append(
            {
                "mode": label,
                "bytes": size,
                "est_tokens": round(size / 4.0, 1),
                "reduction_pct": round(saving, 1),
            }
        )
    return results


def format_markdown_table(results: list[dict[str, Any]]) -> str:
    lines = [
        "| Mode | UTF-8 Bytes | Est. Tokens (~bytes/4) | Reduction vs Full |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in results:
        lines.append(
            f"| {row['mode']} | {row['bytes']} | {row['est_tokens']} | {row['reduction_pct']:.1f}% |"
        )
    return "\n".join(lines)


def main() -> None:
    print(format_markdown_table(run_benchmark()))


if __name__ == "__main__":
    main()
