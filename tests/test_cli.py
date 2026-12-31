"""Unit tests for the mcp-delta CLI."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from mcp_delta.cli import main


class CliTest(unittest.TestCase):
    def test_diff_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            before = Path(tmp) / "before.json"
            after = Path(tmp) / "after.json"
            before.write_text(json.dumps({"server": "a", "players": 5, "tps": 20.0}), encoding="utf-8")
            after.write_text(json.dumps({"server": "a", "players": 7, "tps": 20.0}), encoding="utf-8")

            out = io.StringIO()
            err = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = main(["diff", str(before), str(after), "--scope", "smp", "--stats"])

            self.assertEqual(rc, 0)
            delta = json.loads(out.getvalue())
            self.assertEqual(delta["mode"], "delta")
            self.assertEqual(delta["scope"], "smp")
            self.assertEqual(delta["changed"], {"players": {"before": 5, "after": 7}})
            self.assertIn("[mcp-delta]", err.getvalue())

    def test_budget_command_with_detail_tier(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "snap.json"
            snap.write_text(
                json.dumps(
                    {
                        "server": "smp-01",
                        "status": "healthy",
                        "tps": 20.0,
                        "notes": "x" * 500,
                    }
                ),
                encoding="utf-8",
            )

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = main(
                    [
                        "budget",
                        str(snap),
                        "--max-bytes",
                        "200",
                        "--detail",
                        "minimal",
                        "--minimal-keys",
                        "server,status,tps",
                    ]
                )

            self.assertEqual(rc, 0)
            data = json.loads(out.getvalue())
            self.assertEqual(data["detail"], "minimal")
            self.assertEqual(data["data"], {"server": "smp-01", "status": "healthy", "tps": 20.0})
            self.assertLessEqual(len(out.getvalue().strip().encode("utf-8")), 200)

    def test_bench_command(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = main(["bench"])
        self.assertEqual(rc, 0)
        self.assertIn("Full payload", out.getvalue())
        self.assertIn("Delta (no change)", out.getvalue())

    def test_wrap_without_command_exits_with_error(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as ctx:
                main(["wrap", "--"])
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
