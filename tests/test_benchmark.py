"""Smoke test verifying reproducible benchmark output ordering."""

from __future__ import annotations

import unittest

from mcp_delta.benchmark import format_markdown_table, run_benchmark


class BenchmarkTest(unittest.TestCase):
    def test_reduction_ordering(self) -> None:
        rows = {row["mode"]: row for row in run_benchmark()}
        self.assertLess(rows["Summary tier"]["bytes"], rows["Full payload"]["bytes"])
        self.assertLess(rows["Minimal tier"]["bytes"], rows["Summary tier"]["bytes"])
        self.assertLess(rows["Delta (no change)"]["bytes"], rows["Minimal tier"]["bytes"])
        table = format_markdown_table(list(rows.values()))
        self.assertIn("| Full payload |", table)


if __name__ == "__main__":
    unittest.main()
