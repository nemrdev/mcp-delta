"""Unit and real-subprocess pipe tests for StdioDeltaProxy."""

from __future__ import annotations

import io
import json
import sys
import unittest
from pathlib import Path

from mcp_delta.proxy import StdioDeltaProxy

SRC_DIR = str(Path(__file__).resolve().parents[1] / "src")


def _call_msg(req_id: int, tool: str, args: dict[str, object]) -> str:
    return json.dumps(
        {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {"name": tool, "arguments": args},
        },
        separators=(",", ":"),
    ) + "\n"


def _resp_msg(req_id: int, text: str, *, is_error: bool = False) -> str:
    result: dict[str, object] = {"content": [{"type": "text", "text": text}]}
    if is_error:
        result["isError"] = True
    return json.dumps({"jsonrpc": "2.0", "id": req_id, "result": result}, separators=(",", ":")) + "\n"


def _large_snapshot(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "server": "smp-01",
        "status": "healthy",
        "tps": 20.0,
        "mspt": 14.2,
        "players_online": 12,
        "world": "world_overworld",
        "motd": "Survival SMP - Season 4",
        "plugins": [
            {"name": "LuckPerms", "version": "5.4.150", "enabled": True},
            {"name": "ViaVersion", "version": "5.2.0", "enabled": True},
            {"name": "EssentialsX", "version": "2.21.0", "enabled": True},
            {"name": "PlaceholderAPI", "version": "2.11.6", "enabled": True},
        ],
    }
    base.update(overrides)
    return base


class StdioDeltaProxyTest(unittest.TestCase):
    def test_full_then_unchanged_then_single_field_delta(self) -> None:
        proxy = StdioDeltaProxy()
        snap1 = json.dumps(_large_snapshot(), separators=(",", ":"))
        snap2 = json.dumps(_large_snapshot(players_online=13), separators=(",", ":"))

        proxy.process_client_line(_call_msg(1, "inspect_server", {"id": "smp-01"}))
        out1 = json.loads(proxy.process_server_line(_resp_msg(1, snap1)))
        self.assertEqual(out1["result"]["content"][0]["text"], snap1)

        proxy.process_client_line(_call_msg(2, "inspect_server", {"id": "smp-01"}))
        out2_text = json.loads(proxy.process_server_line(_resp_msg(2, snap1)))["result"]["content"][0]["text"]
        out2 = json.loads(out2_text)
        self.assertEqual(out2["mode"], "delta")
        self.assertNotIn("changed", out2)
        self.assertLess(len(out2_text.encode("utf-8")), len(snap1.encode("utf-8")))

        proxy.process_client_line(_call_msg(3, "inspect_server", {"id": "smp-01"}))
        out3_text = json.loads(proxy.process_server_line(_resp_msg(3, snap2)))["result"]["content"][0]["text"]
        out3 = json.loads(out3_text)
        self.assertEqual(out3["mode"], "delta")
        self.assertEqual(out3["changed"], {"players_online": {"before": 12, "after": 13}})
        self.assertLess(len(out3_text.encode("utf-8")), len(snap2.encode("utf-8")))

        self.assertEqual(proxy.stats.total_calls, 3)
        self.assertEqual(proxy.stats.transformed_calls, 2)
        self.assertGreater(proxy.stats.bytes_saved, 0)

    def test_no_inflation_guard_keeps_original_when_delta_is_larger(self) -> None:
        proxy = StdioDeltaProxy()
        tiny1 = '{"a":1}'
        tiny2 = '{"a":2}'

        proxy.process_client_line(_call_msg(1, "tiny", {}))
        proxy.process_server_line(_resp_msg(1, tiny1))

        proxy.process_client_line(_call_msg(2, "tiny", {}))
        raw_out = proxy.process_server_line(_resp_msg(2, tiny2))
        self.assertEqual(json.loads(raw_out)["result"]["content"][0]["text"], tiny2)
        self.assertEqual(proxy.stats.transformed_calls, 0)

    def test_errors_and_is_error_pass_through_untouched(self) -> None:
        proxy = StdioDeltaProxy()
        snap = json.dumps(_large_snapshot(), separators=(",", ":"))

        proxy.process_client_line(_call_msg(1, "status", {}))
        err_resp = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "error": {"code": -32000, "message": "boom"}},
            separators=(",", ":"),
        ) + "\n"
        self.assertEqual(proxy.process_server_line(err_resp), err_resp)

        proxy.process_client_line(_call_msg(2, "status", {}))
        is_err = _resp_msg(2, snap, is_error=True)
        self.assertEqual(proxy.process_server_line(is_err), is_err)
        self.assertEqual(proxy.stats.total_calls, 0)

    def test_scopes_are_isolated_by_canonical_arguments(self) -> None:
        proxy = StdioDeltaProxy()
        snap = json.dumps(_large_snapshot(), separators=(",", ":"))

        proxy.process_client_line(_call_msg(1, "status", {"a": 1, "b": 2}))
        proxy.process_server_line(_resp_msg(1, snap))

        # Different argument should receive full snapshot, not a delta.
        proxy.process_client_line(_call_msg(2, "status", {"a": 99, "b": 2}))
        out2 = json.loads(proxy.process_server_line(_resp_msg(2, snap)))
        self.assertEqual(out2["result"]["content"][0]["text"], snap)

        # Reordered identical keys must match the first scope.
        proxy.process_client_line(_call_msg(3, "status", {"b": 2, "a": 1}))
        out3 = json.loads(
            json.loads(proxy.process_server_line(_resp_msg(3, snap)))["result"]["content"][0]["text"]
        )
        self.assertEqual(out3["mode"], "delta")

    def test_exclude_and_only_tool_filters(self) -> None:
        snap = json.dumps(_large_snapshot(), separators=(",", ":"))

        excluded = StdioDeltaProxy(exclude_tools=("write_file",))
        excluded.process_client_line(_call_msg(1, "write_file", {}))
        excluded.process_server_line(_resp_msg(1, snap))
        excluded.process_client_line(_call_msg(2, "write_file", {}))
        self.assertEqual(
            json.loads(excluded.process_server_line(_resp_msg(2, snap)))["result"]["content"][0]["text"],
            snap,
        )
        self.assertEqual(excluded.stats.total_calls, 0)

        only = StdioDeltaProxy(only_tools=("get_status",))
        only.process_client_line(_call_msg(1, "other", {}))
        only.process_server_line(_resp_msg(1, snap))
        only.process_client_line(_call_msg(2, "other", {}))
        self.assertEqual(
            json.loads(only.process_server_line(_resp_msg(2, snap)))["result"]["content"][0]["text"],
            snap,
        )
        self.assertEqual(only.stats.total_calls, 0)

    def test_malformed_lines_pass_through(self) -> None:
        proxy = StdioDeltaProxy()
        bad = "not json at all\n"
        self.assertEqual(proxy.process_client_line(bad), bad)
        self.assertEqual(proxy.process_server_line(bad), bad)

    def test_plain_text_unchanged_and_budget_truncation(self) -> None:
        proxy = StdioDeltaProxy(max_bytes=80)
        long_text = "server log line: everything looks completely healthy right now. " * 4

        proxy.process_client_line(_call_msg(1, "logs", {}))
        out1 = json.loads(proxy.process_server_line(_resp_msg(1, long_text)))["result"]["content"][0]["text"]
        self.assertLessEqual(len(out1.encode("utf-8")), 80)

        proxy.process_client_line(_call_msg(2, "logs", {}))
        out2_text = json.loads(proxy.process_server_line(_resp_msg(2, long_text)))["result"]["content"][0]["text"]
        self.assertEqual(json.loads(out2_text)["_mcp_delta"]["mode"], "unchanged")

    def test_run_subprocess_over_real_stdio_pipes(self) -> None:
        server_code = (
            "import json, sys\n"
            "snap1 = json.dumps({'server':'smp','status':'ok','tps':20.0,'players':10,'notes':'x'*120})\n"
            "snap2 = json.dumps({'server':'smp','status':'ok','tps':20.0,'players':11,'notes':'x'*120})\n"
            "for line in sys.stdin:\n"
            "    msg = json.loads(line)\n"
            "    rid = msg['id']\n"
            "    text = snap1 if rid in (1, 2) else snap2\n"
            "    resp = {'jsonrpc':'2.0','id':rid,'result':{'content':[{'type':'text','text':text}]}}\n"
            "    sys.stdout.write(json.dumps(resp) + '\\n')\n"
            "    sys.stdout.flush()\n"
        )
        client_input = io.StringIO(
            _call_msg(1, "inspect", {"id": "smp"})
            + _call_msg(2, "inspect", {"id": "smp"})
            + _call_msg(3, "inspect", {"id": "smp"})
        )
        client_output = io.StringIO()
        err_output = io.StringIO()

        proxy = StdioDeltaProxy()
        rc = proxy.run_subprocess(
            [sys.executable, "-c", server_code],
            stdin=client_input,
            stdout=client_output,
            stderr=err_output,
            emit_stats=True,
        )
        self.assertEqual(rc, 0)

        lines = [json.loads(line) for line in client_output.getvalue().splitlines() if line.strip()]
        self.assertEqual(len(lines), 3)

        t1 = json.loads(lines[0]["result"]["content"][0]["text"])
        t2 = json.loads(lines[1]["result"]["content"][0]["text"])
        t3 = json.loads(lines[2]["result"]["content"][0]["text"])

        self.assertEqual(t1["players"], 10)
        self.assertEqual(t2["mode"], "delta")
        self.assertNotIn("changed", t2)
        self.assertEqual(t3["mode"], "delta")
        self.assertEqual(t3["changed"], {"players": {"before": 10, "after": 11}})
        self.assertIn("[mcp-delta]", err_output.getvalue())


if __name__ == "__main__":
    unittest.main()
