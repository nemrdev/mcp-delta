"""Command-line interface for mcp-delta."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import benchmark
from .cursor import DeltaTracker
from .disclosure import DetailLevel, apply_budget, project_fields
from .proxy import StdioDeltaProxy


def _split_csv(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(item.strip() for item in value.split(",") if item.strip())


def _read_json_mapping(source: str) -> dict[str, object]:
    if source == "-":
        raw = sys.stdin.read()
    else:
        raw = Path(source).read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {source}")
    return data


def _json_bytes(value: object) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcp-delta",
        description="Zero-dependency delta proxy, diffing, and byte-budget CLI for MCP tools.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_wrap = sub.add_parser(
        "wrap",
        help="Wrap an MCP stdio server command and diff repeated tool responses.",
    )
    p_wrap.add_argument("--max-bytes", type=int, default=None, help="Optional UTF-8 byte cap.")
    p_wrap.add_argument(
        "--max-cursors",
        type=int,
        default=64,
        help="Maximum retained snapshots per tool/argument scope (default: 64).",
    )
    p_wrap.add_argument(
        "--exclude",
        default="",
        help="Comma-separated tool names to pass through untouched.",
    )
    p_wrap.add_argument(
        "--only",
        default="",
        help="Comma-separated allowlist of tool names to transform.",
    )
    p_wrap.add_argument(
        "--stats",
        action="store_true",
        help="Print cumulative byte savings summary to stderr on exit.",
    )
    p_wrap.add_argument(
        "server_command",
        nargs=argparse.REMAINDER,
        help="Target MCP server command after '--'.",
    )

    p_diff = sub.add_parser(
        "diff",
        help="Compute a compact delta between two JSON snapshot files.",
    )
    p_diff.add_argument("before", help="Path to the earlier JSON object.")
    p_diff.add_argument("after", help="Path to the later JSON object.")
    p_diff.add_argument("--scope", default="default", help="Scope label (default: default).")
    p_diff.add_argument("--max-bytes", type=int, default=None, help="Optional UTF-8 byte cap.")
    p_diff.add_argument("--stats", action="store_true", help="Print byte savings to stderr.")

    p_budget = sub.add_parser(
        "budget",
        help="Project a JSON payload to a detail tier and enforce a UTF-8 byte budget.",
    )
    p_budget.add_argument("input", help="Path to a JSON object file, or '-' for stdin.")
    p_budget.add_argument("--max-bytes", type=int, required=True, help="Maximum UTF-8 bytes.")
    p_budget.add_argument(
        "--detail",
        choices=[tier.value for tier in DetailLevel],
        default=None,
        help="Optional progressive disclosure tier before budgeting.",
    )
    p_budget.add_argument("--minimal-keys", default="", help="Comma-separated minimal keys.")
    p_budget.add_argument("--summary-keys", default="", help="Comma-separated summary keys.")

    sub.add_parser("bench", help="Run the reproducible synthetic benchmark.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "wrap":
        cmd = list(args.server_command)
        if cmd and cmd[0] == "--":
            cmd = cmd[1:]
        if not cmd:
            parser.error("wrap requires a target server command after '--'")
        proxy = StdioDeltaProxy(
            max_bytes=args.max_bytes,
            max_cursors_per_scope=args.max_cursors,
            exclude_tools=_split_csv(args.exclude),
            only_tools=_split_csv(args.only),
        )
        return proxy.run_subprocess(cmd, emit_stats=args.stats)

    if args.command == "diff":
        before = _read_json_mapping(args.before)
        after = _read_json_mapping(args.after)
        tracker = DeltaTracker(max_cursors_per_scope=4)
        first = tracker.snapshot(args.scope, before)
        delta = tracker.snapshot(args.scope, after, cursor=first.cursor)
        payload = delta.to_dict()
        if args.max_bytes is not None:
            payload = apply_budget(payload, args.max_bytes)
        print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
        if args.stats:
            full_b = _json_bytes(after)
            out_b = _json_bytes(payload)
            saved = max(0, full_b - out_b)
            pct = (saved / full_b * 100.0) if full_b else 0.0
            print(
                f"[mcp-delta] full={full_b}B delta={out_b}B saved={saved}B ({pct:.1f}%)",
                file=sys.stderr,
            )
        return 0

    if args.command == "budget":
        data = _read_json_mapping(args.input)
        target = data
        next_tier = None
        if args.detail is not None:
            level = DetailLevel(args.detail)
            target = project_fields(
                data,
                level=level,
                minimal_keys=_split_csv(args.minimal_keys),
                summary_keys=_split_csv(args.summary_keys),
            )
            next_tier = level.next_level()
        bounded = apply_budget(target, args.max_bytes, next_detail=next_tier)
        print(json.dumps(bounded, ensure_ascii=False, separators=(",", ":")))
        return 0

    if args.command == "bench":
        benchmark.main()
        return 0

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
