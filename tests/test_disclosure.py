"""Unit tests for progressive disclosure and deterministic byte budgets."""

from __future__ import annotations

import json
import unittest

from mcp_delta import DetailLevel, apply_budget, project_fields


def _json_bytes(obj: object) -> int:
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


class DisclosureTest(unittest.TestCase):
    def setUp(self) -> None:
        self.payload = {
            "server": "smp-01",
            "status": "running",
            "tps": 19.9,
            "memory_mb": 3400,
            "warnings": ["disk slow", "chunk spike"],
            "plugins": [{"name": f"p{i}", "version": "1.0.0"} for i in range(12)],
        }

    def test_minimal_summary_detail_tiers_do_not_mutate_input(self) -> None:
        minimal = project_fields(
            self.payload,
            level=DetailLevel.MINIMAL,
            minimal_keys=("server", "status"),
            summary_keys=("tps", "memory_mb"),
        )
        summary = project_fields(
            self.payload,
            level="summary",
            minimal_keys=("server", "status"),
            summary_keys=("tps", "memory_mb"),
        )
        detail = project_fields(self.payload, level=DetailLevel.DETAIL)

        self.assertEqual(minimal["detail"], "minimal")
        self.assertEqual(minimal["next_detail"], "summary")
        self.assertEqual(set(minimal["data"].keys()), {"server", "status"})

        self.assertEqual(summary["detail"], "summary")
        self.assertEqual(summary["next_detail"], "detail")
        self.assertEqual(set(summary["data"].keys()), {"server", "status", "tps", "memory_mb"})

        self.assertEqual(detail["detail"], "detail")
        self.assertNotIn("next_detail", detail)
        self.assertEqual(detail["data"], self.payload)

        minimal["data"]["server"] = "mutated"
        self.assertEqual(self.payload["server"], "smp-01")

    def test_apply_budget_under_limit_leaves_payload_clean(self) -> None:
        small = {"ok": True, "tps": 20.0}
        result = apply_budget(small, max_bytes=200)
        self.assertEqual(result, small)
        self.assertNotIn("_budget", result)

    def test_apply_budget_truncates_lists_and_records_metadata(self) -> None:
        result = apply_budget(self.payload, max_bytes=260, next_detail=DetailLevel.DETAIL)
        self.assertLessEqual(_json_bytes(result), 260)
        self.assertTrue(result["_budget"]["truncated"])
        self.assertEqual(result["_budget"]["next_detail"], "detail")
        self.assertGreater(result["_budget"]["omitted"].get("plugins", 0), 0)
        self.assertEqual(len(self.payload["plugins"]), 12)

    def test_apply_budget_handles_multibyte_utf8_strings(self) -> None:
        payload = {"message": "çğıöşü " * 60}
        result = apply_budget(payload, max_bytes=180)
        encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.assertLessEqual(len(encoded), 180)
        # Round-trip UTF-8 JSON must remain valid
        parsed = json.loads(encoded.decode("utf-8"))
        self.assertTrue(parsed["_budget"]["truncated"])

    def test_apply_budget_rejects_non_positive_budget(self) -> None:
        with self.assertRaises(ValueError):
            apply_budget({"a": 1}, max_bytes=0)


if __name__ == "__main__":
    unittest.main()
