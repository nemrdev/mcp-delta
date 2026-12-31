"""Unit tests for cursor-based state diffing."""

from __future__ import annotations

import unittest

from mcp_delta import DeltaTracker


class CursorDeltaTest(unittest.TestCase):
    def test_initial_full_then_unchanged_then_changed(self) -> None:
        tracker = DeltaTracker()
        base = {
            "status": "running",
            "players": 10,
            "env": {"java": "25", "flags": "-Xmx4G"},
            "extra": "remove-me",
        }

        first = tracker.snapshot("smp", base)
        self.assertEqual(first.mode, "full")
        self.assertFalse(first.expired_cursor)
        self.assertEqual(first.added, base)
        self.assertTrue(first.has_changes())

        same = tracker.snapshot("smp", base, cursor=first.cursor)
        self.assertEqual(same.mode, "delta")
        self.assertFalse(same.has_changes())
        self.assertEqual(same.unchanged_count, 4)

        updated = {
            "status": "running",
            "players": 12,
            "env": {"java": "25", "flags": "-Xmx6G"},
            "maintenance": False,
        }
        diff = tracker.snapshot("smp", updated, cursor=same.cursor)
        self.assertEqual(diff.mode, "delta")
        self.assertEqual(diff.added, {"maintenance": False})
        self.assertEqual(diff.removed, ["extra"])
        self.assertEqual(
            diff.changed,
            {
                "players": {"before": 10, "after": 12},
                "env": {"changed": {"flags": {"before": "-Xmx4G", "after": "-Xmx6G"}}},
            },
        )
        self.assertEqual(diff.unchanged_count, 1)

    def test_unknown_and_evicted_cursor_falls_back_to_full(self) -> None:
        tracker = DeltaTracker(max_cursors_per_scope=2)
        s1 = tracker.snapshot("hub", {"v": 1})
        s2 = tracker.snapshot("hub", {"v": 2}, cursor=s1.cursor)
        s3 = tracker.snapshot("hub", {"v": 3}, cursor=s2.cursor)

        # s1 was evicted when s3 was inserted
        res_evicted = tracker.snapshot("hub", {"v": 4}, cursor=s1.cursor)
        self.assertEqual(res_evicted.mode, "full")
        self.assertTrue(res_evicted.expired_cursor)

        res_unknown = tracker.snapshot("hub", {"v": 5}, cursor="hub:999")
        self.assertEqual(res_unknown.mode, "full")
        self.assertTrue(res_unknown.expired_cursor)

        # s3 should still exist before eviction happens (Wait: s3 is still within last 2)
        tracker.clear("hub")
        after_clear = tracker.snapshot("hub", {"v": 6}, cursor=s3.cursor)
        self.assertEqual(after_clear.mode, "full")
        self.assertTrue(after_clear.expired_cursor)

    def test_scopes_are_isolated(self) -> None:
        tracker = DeltaTracker()
        smp = tracker.snapshot("smp", {"tps": 20.0})
        hub = tracker.snapshot("hub", {"tps": 19.5}, cursor=smp.cursor)
        self.assertEqual(hub.mode, "full")
        self.assertTrue(hub.expired_cursor)

    def test_invalid_max_cursors_raises(self) -> None:
        with self.assertRaises(ValueError):
            DeltaTracker(max_cursors_per_scope=0)


if __name__ == "__main__":
    unittest.main()
