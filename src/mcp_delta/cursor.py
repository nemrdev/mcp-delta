"""Cursor-based state diffing so agents only fetch what changed."""

from __future__ import annotations

import copy
import threading
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Mapping


def _diff_dicts(
    previous: Mapping[str, Any],
    current: Mapping[str, Any],
) -> tuple[dict[str, Any], list[str], dict[str, Any], int]:
    """Compute (added, removed, changed, unchanged_count) recursively for dicts."""
    added: dict[str, Any] = {}
    removed: list[str] = []
    changed: dict[str, Any] = {}
    unchanged_count = 0

    for key in previous:
        if key not in current:
            removed.append(key)

    for key, cur_val in current.items():
        if key not in previous:
            added[key] = copy.deepcopy(cur_val)
            continue
        prev_val = previous[key]
        if prev_val == cur_val:
            unchanged_count += 1
        elif isinstance(prev_val, Mapping) and isinstance(cur_val, Mapping):
            sub_added, sub_removed, sub_changed, _ = _diff_dicts(prev_val, cur_val)
            nested: dict[str, Any] = {}
            if sub_added:
                nested["added"] = sub_added
            if sub_removed:
                nested["removed"] = sub_removed
            if sub_changed:
                nested["changed"] = sub_changed
            if nested:
                changed[key] = nested
            else:
                unchanged_count += 1
        else:
            changed[key] = {
                "before": copy.deepcopy(prev_val),
                "after": copy.deepcopy(cur_val),
            }

    return added, removed, changed, unchanged_count


@dataclass(frozen=True)
class DeltaResult:
    """Result returned by `DeltaTracker.snapshot`."""

    scope: str
    cursor: str
    mode: str  # "full" or "delta"
    expired_cursor: bool
    added: dict[str, Any]
    removed: list[str]
    changed: dict[str, Any]
    unchanged_count: int

    def has_changes(self) -> bool:
        return bool(self.added or self.removed or self.changed)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "scope": self.scope,
            "cursor": self.cursor,
            "mode": self.mode,
            "unchanged_count": self.unchanged_count,
        }
        if self.expired_cursor:
            payload["expired_cursor"] = True
        if self.added:
            payload["added"] = self.added
        if self.removed:
            payload["removed"] = self.removed
        if self.changed:
            payload["changed"] = self.changed
        return payload


class DeltaTracker:
    """Thread-safe bounded cursor store for computing minimal state deltas."""

    def __init__(self, max_cursors_per_scope: int = 64) -> None:
        if max_cursors_per_scope <= 0:
            raise ValueError("max_cursors_per_scope must be positive")
        self._max_cursors = max_cursors_per_scope
        self._lock = threading.Lock()
        self._seq: dict[str, int] = {}
        self._snapshots: dict[str, OrderedDict[str, dict[str, Any]]] = {}

    def snapshot(
        self,
        scope: str,
        state: Mapping[str, Any],
        *,
        cursor: str | None = None,
    ) -> DeltaResult:
        """Record `state` for `scope` and return either a full snapshot or a delta."""
        copied = copy.deepcopy(dict(state))
        with self._lock:
            history = self._snapshots.setdefault(scope, OrderedDict())
            previous = history.get(cursor) if cursor is not None else None
            expired = cursor is not None and previous is None

            seq = self._seq.get(scope, 0) + 1
            self._seq[scope] = seq
            new_cursor = f"{scope}:{seq}"

            history[new_cursor] = copied
            while len(history) > self._max_cursors:
                history.popitem(last=False)

        if previous is None:
            return DeltaResult(
                scope=scope,
                cursor=new_cursor,
                mode="full",
                expired_cursor=expired,
                added=copy.deepcopy(copied),
                removed=[],
                changed={},
                unchanged_count=0,
            )

        added, removed, changed, unchanged = _diff_dicts(previous, copied)
        return DeltaResult(
            scope=scope,
            cursor=new_cursor,
            mode="delta",
            expired_cursor=False,
            added=added,
            removed=removed,
            changed=changed,
            unchanged_count=unchanged,
        )

    def clear(self, scope: str | None = None) -> None:
        """Clear stored snapshots for one scope or all scopes."""
        with self._lock:
            if scope is None:
                self._snapshots.clear()
                self._seq.clear()
            else:
                self._snapshots.pop(scope, None)
                self._seq.pop(scope, None)
