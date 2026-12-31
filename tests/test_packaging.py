"""Packaging metadata and PEP 561 marker checks (stdlib-only)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

import mcp_delta

ROOT = Path(__file__).resolve().parents[1]


class PackagingTest(unittest.TestCase):
    def test_py_typed_marker_present(self) -> None:
        pkg_dir = Path(mcp_delta.__file__).resolve().parent
        marker = pkg_dir / "py.typed"
        self.assertTrue(marker.is_file(), f"Missing PEP 561 marker at {marker}")

    def test_all_exports_exist(self) -> None:
        for name in mcp_delta.__all__:
            self.assertTrue(hasattr(mcp_delta, name), f"Missing exported symbol: {name}")

    def test_version_matches_pyproject(self) -> None:
        pyproject_text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject_text, flags=re.MULTILINE)
        self.assertIsNotNone(match, "Could not find version in pyproject.toml")
        assert match is not None
        self.assertEqual(mcp_delta.__version__, match.group(1))


if __name__ == "__main__":
    unittest.main()
