"""Progressive disclosure projections and deterministic JSON byte budgets."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from enum import Enum
from typing import Any, Iterable, Mapping


class DetailLevel(str, Enum):
    """Standard response verbosity tiers for MCP / agent tools."""

    MINIMAL = "minimal"
    SUMMARY = "summary"
    DETAIL = "detail"

    def next_level(self) -> DetailLevel | None:
        if self is DetailLevel.MINIMAL:
            return DetailLevel.SUMMARY
        if self is DetailLevel.SUMMARY:
            return DetailLevel.DETAIL
        return None


def _json_size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _truncate_utf8(text: str, max_bytes: int) -> str:
    if max_bytes <= 0:
        return ""
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    suffix = "..."
    if max_bytes <= len(suffix):
        return suffix[:max_bytes]
    budget = max_bytes - len(suffix)
    return encoded[:budget].decode("utf-8", errors="ignore") + suffix


@dataclass(frozen=True)
class ProgressiveEnvelope:
    """Wrapper pairing a projected payload with next-tier metadata."""

    level: DetailLevel
    data: dict[str, Any]
    next_detail: DetailLevel | None = None
    budget: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "detail": self.level.value,
            "data": self.data,
        }
        if self.next_detail is not None:
            out["next_detail"] = self.next_detail.value
        if self.budget is not None:
            out["_budget"] = self.budget
        return out


def project_fields(
    payload: Mapping[str, Any],
    *,
    level: DetailLevel | str = DetailLevel.SUMMARY,
    minimal_keys: Iterable[str] = (),
    summary_keys: Iterable[str] = (),
    include_next_detail: bool = True,
) -> dict[str, Any]:
    """Return a deep-copied dict projected to the requested detail tier.

    Input mappings are never mutated.
    """
    resolved = level if isinstance(level, DetailLevel) else DetailLevel(level)
    if resolved is DetailLevel.MINIMAL:
        keys = set(minimal_keys)
        data = {k: copy.deepcopy(v) for k, v in payload.items() if k in keys}
    elif resolved is DetailLevel.SUMMARY:
        keys = set(minimal_keys) | set(summary_keys)
        data = {k: copy.deepcopy(v) for k, v in payload.items() if k in keys}
    else:
        data = copy.deepcopy(dict(payload))

    next_tier = resolved.next_level() if include_next_detail else None
    return ProgressiveEnvelope(level=resolved, data=data, next_detail=next_tier).to_dict()


def apply_budget(
    payload: Mapping[str, Any],
    max_bytes: int,
    *,
    next_detail: DetailLevel | str | None = None,
) -> dict[str, Any]:
    """Enforce a deterministic UTF-8 compact JSON byte budget on a dict payload.

    Long lists are shortened from the tail and long strings are truncated on UTF-8
    character boundaries while preserving valid JSON and returning `_budget` metadata.
    Input mappings are never mutated.
    """
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")

    next_value = (
        next_detail.value if isinstance(next_detail, DetailLevel) else next_detail
    )
    working: dict[str, Any] = copy.deepcopy(dict(payload))
    actual = _json_size(working)
    if actual <= max_bytes:
        return working

    omitted: dict[str, int] = {}

    def _meta(current_bytes: int) -> dict[str, Any]:
        meta: dict[str, Any] = {
            "max_bytes": max_bytes,
            "actual_bytes": current_bytes,
            "truncated": True,
            "omitted": dict(omitted),
        }
        if next_value is not None:
            meta["next_detail"] = next_value
        return meta

    def _fit() -> int:
        working["_budget"] = _meta(0)
        size = _json_size(working)
        working["_budget"]["actual_bytes"] = size
        size = _json_size(working)
        working["_budget"]["actual_bytes"] = size
        return size

    # Pass 1: trim longest list fields one item at a time.
    while _fit() > max_bytes:
        list_keys = [
            k for k, v in working.items() if k != "_budget" and isinstance(v, list) and v
        ]
        if not list_keys:
            break
        target = max(list_keys, key=lambda k: _json_size(working[k]))
        working[target].pop()
        omitted[target] = omitted.get(target, 0) + 1

    # Pass 2: halve longest string fields on valid UTF-8 boundaries.
    while _fit() > max_bytes:
        str_keys = [
            k
            for k, v in working.items()
            if k != "_budget" and isinstance(v, str) and len(v) > 8
        ]
        if not str_keys:
            break
        target = max(str_keys, key=lambda k: len(working[k].encode("utf-8")))
        cur_bytes = len(working[target].encode("utf-8"))
        new_limit = max(4, cur_bytes // 2)
        trimmed = _truncate_utf8(working[target], new_limit)
        if trimmed == working[target]:
            break
        working[target] = trimmed
        omitted[target] = omitted.get(target, 0) + 1

    # Pass 3: drop largest remaining non-budget keys if still over budget.
    while _fit() > max_bytes:
        droppable = [k for k in working.keys() if k != "_budget"]
        if not droppable:
            break
        target = max(droppable, key=lambda k: _json_size(working[k]))
        working.pop(target)
        omitted[target] = omitted.get(target, 0) + 1

    final_size = _fit()
    if final_size > max_bytes:
        # Extreme budget smaller than full metadata: emit compact marker.
        minimal_meta: dict[str, Any] = {
            "max_bytes": max_bytes,
            "actual_bytes": final_size,
            "truncated": True,
        }
        if next_value is not None:
            minimal_meta["next_detail"] = next_value
        return {"_budget": minimal_meta}

    return working
