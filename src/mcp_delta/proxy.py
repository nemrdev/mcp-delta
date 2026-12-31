"""Zero-dependency MCP JSON-RPC stdio delta & byte-budget proxy."""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import threading
from collections import OrderedDict
from dataclasses import dataclass
from typing import IO, Any, Iterable, Sequence

from .cursor import DeltaTracker
from .disclosure import apply_budget

_MAX_PENDING_REQUESTS = 1024
_TRUNCATION_SUFFIX = "\n...[truncated by mcp-delta]"


def _compact_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _utf8_len(text: str) -> int:
    return len(text.encode("utf-8"))


def _truncate_text_utf8(text: str, max_bytes: int) -> str:
    if max_bytes <= 0:
        return ""
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    suffix_bytes = _TRUNCATION_SUFFIX.encode("utf-8")
    if max_bytes <= len(suffix_bytes):
        return encoded[:max_bytes].decode("utf-8", errors="ignore")
    budget = max_bytes - len(suffix_bytes)
    return encoded[:budget].decode("utf-8", errors="ignore") + _TRUNCATION_SUFFIX


@dataclass
class ProxyStats:
    """Cumulative byte-reduction counters collected by `StdioDeltaProxy`."""

    total_calls: int = 0
    transformed_calls: int = 0
    original_bytes: int = 0
    emitted_bytes: int = 0

    @property
    def bytes_saved(self) -> int:
        return max(0, self.original_bytes - self.emitted_bytes)

    @property
    def reduction_pct(self) -> float:
        if self.original_bytes <= 0:
            return 0.0
        return (self.bytes_saved / self.original_bytes) * 100.0

    def format_summary(self) -> str:
        return (
            f"[mcp-delta] calls={self.total_calls} transformed={self.transformed_calls} "
            f"bytes={self.original_bytes}->{self.emitted_bytes} "
            f"saved={self.bytes_saved}B ({self.reduction_pct:.1f}%)"
        )


class StdioDeltaProxy:
    """Line-oriented JSON-RPC proxy that diffs repeated MCP `tools/call` outputs.

    Design invariants:
    - Non-`tools/call` messages, JSON-RPC errors, `isError: true` results, and
      malformed lines always pass through untouched.
    - Strict no-inflation guard: a response payload is only replaced when the
      transformed text is strictly smaller in UTF-8 bytes than the original.
    - Scopes are isolated by `(tool_name, canonical_arguments_json)`.
    """

    def __init__(
        self,
        *,
        max_bytes: int | None = None,
        max_cursors_per_scope: int = 64,
        exclude_tools: Iterable[str] = (),
        only_tools: Iterable[str] = (),
    ) -> None:
        if max_bytes is not None and max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self._max_bytes = max_bytes
        self._tracker = DeltaTracker(max_cursors_per_scope=max_cursors_per_scope)
        self._exclude_tools = {name.strip() for name in exclude_tools if name.strip()}
        self._only_tools = {name.strip() for name in only_tools if name.strip()}
        self._lock = threading.Lock()
        self._pending: OrderedDict[Any, tuple[str, str]] = OrderedDict()
        self._last_cursor: dict[str, str] = {}
        self._last_text_hash: dict[str, str] = {}
        self.stats = ProxyStats()

    def _tool_allowed(self, tool_name: str) -> bool:
        if self._only_tools and tool_name not in self._only_tools:
            return False
        if tool_name in self._exclude_tools:
            return False
        return True

    def process_client_line(self, line: str) -> str:
        """Observe a client-to-server JSON-RPC line and return it untouched."""
        stripped = line.strip()
        if not stripped:
            return line
        try:
            msg = json.loads(stripped)
        except json.JSONDecodeError:
            return line
        if not isinstance(msg, dict):
            return line
        if msg.get("method") != "tools/call" or "id" not in msg:
            return line

        params = msg.get("params")
        if not isinstance(params, dict):
            return line
        tool_name = params.get("name")
        if not isinstance(tool_name, str) or not self._tool_allowed(tool_name):
            return line

        arguments = params.get("arguments")
        try:
            canonical_args = json.dumps(
                arguments if arguments is not None else {},
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            )
        except TypeError:
            return line

        scope_key = f"{tool_name}:{canonical_args}"
        req_id = msg["id"]
        if not isinstance(req_id, (str, int)):
            return line

        with self._lock:
            self._pending[req_id] = (tool_name, scope_key)
            self._pending.move_to_end(req_id)
            while len(self._pending) > _MAX_PENDING_REQUESTS:
                self._pending.popitem(last=False)
        return line

    def process_server_line(self, line: str) -> str:
        """Transform a server-to-client JSON-RPC line if it shrinks the payload."""
        ending = ""
        if line.endswith("\r\n"):
            ending = "\r\n"
        elif line.endswith("\n"):
            ending = "\n"

        stripped = line.strip()
        if not stripped:
            return line
        try:
            msg = json.loads(stripped)
        except json.JSONDecodeError:
            return line
        if not isinstance(msg, dict) or "id" not in msg:
            return line

        req_id = msg["id"]
        if not isinstance(req_id, (str, int)):
            return line

        with self._lock:
            pending_entry = self._pending.pop(req_id, None)
        if pending_entry is None:
            return line

        if "error" in msg:
            return line
        result = msg.get("result")
        if not isinstance(result, dict) or result.get("isError"):
            return line

        content = result.get("content")
        if not isinstance(content, list) or len(content) != 1:
            return line
        item = content[0]
        if not isinstance(item, dict) or item.get("type") != "text":
            return line
        orig_text = item.get("text")
        if not isinstance(orig_text, str):
            return line

        _tool_name, scope_key = pending_entry
        orig_bytes = _utf8_len(orig_text)
        candidate_text = self._transform_text(scope_key, orig_text, orig_bytes)

        with self._lock:
            self.stats.total_calls += 1
            self.stats.original_bytes += orig_bytes
            if candidate_text is not None and _utf8_len(candidate_text) < orig_bytes:
                self.stats.transformed_calls += 1
                self.stats.emitted_bytes += _utf8_len(candidate_text)
                item["text"] = candidate_text
                return _compact_json(msg) + ending
            self.stats.emitted_bytes += orig_bytes
            return line

    def _transform_text(self, scope_key: str, orig_text: str, orig_bytes: int) -> str | None:
        parsed: Any = None
        is_json_dict = False
        try:
            parsed = json.loads(orig_text)
            is_json_dict = isinstance(parsed, dict)
        except json.JSONDecodeError:
            is_json_dict = False

        if is_json_dict:
            with self._lock:
                prev_cursor = self._last_cursor.get(scope_key)
                delta = self._tracker.snapshot(scope_key, parsed, cursor=prev_cursor)
                self._last_cursor[scope_key] = delta.cursor
            if delta.mode == "delta":
                payload = delta.to_dict()
                if self._max_bytes is not None:
                    payload = apply_budget(payload, self._max_bytes)
                return _compact_json(payload)
            if self._max_bytes is not None and orig_bytes > self._max_bytes:
                return _compact_json(apply_budget(parsed, self._max_bytes))
            return None

        # Plain non-JSON text: detect identical repeats or apply UTF-8 budget.
        digest = hashlib.sha256(orig_text.encode("utf-8")).hexdigest()
        with self._lock:
            prev_digest = self._last_text_hash.get(scope_key)
            self._last_text_hash[scope_key] = digest

        if prev_digest == digest:
            return _compact_json(
                {"_mcp_delta": {"mode": "unchanged", "original_bytes": orig_bytes}}
            )
        if self._max_bytes is not None and orig_bytes > self._max_bytes:
            return _truncate_text_utf8(orig_text, self._max_bytes)
        return None

    def run_subprocess(
        self,
        command: Sequence[str],
        *,
        stdin: IO[str] | None = None,
        stdout: IO[str] | None = None,
        stderr: IO[str] | None = None,
        emit_stats: bool = False,
    ) -> int:
        """Spawn an MCP stdio server subprocess and proxy lines bidirectionally."""
        if not command:
            raise ValueError("command must not be empty")

        client_in = stdin if stdin is not None else sys.stdin
        client_out = stdout if stdout is not None else sys.stdout
        err_out = stderr if stderr is not None else sys.stderr

        stderr_fd_supported = False
        try:
            err_out.fileno()
            stderr_fd_supported = True
        except (AttributeError, io.UnsupportedOperation, OSError, ValueError):
            stderr_fd_supported = False

        proc = subprocess.Popen(
            list(command),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=err_out if stderr_fd_supported else subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        assert proc.stdin is not None
        assert proc.stdout is not None

        def _pump_client() -> None:
            try:
                for line in client_in:
                    out_line = self.process_client_line(line)
                    try:
                        proc.stdin.write(out_line)
                        proc.stdin.flush()
                    except BrokenPipeError:
                        break
            finally:
                try:
                    proc.stdin.close()
                except OSError:
                    pass

        def _pump_server() -> None:
            for line in proc.stdout:
                out_line = self.process_server_line(line)
                try:
                    client_out.write(out_line)
                    client_out.flush()
                except BrokenPipeError:
                    break

        threads: list[threading.Thread] = [
            threading.Thread(target=_pump_client, daemon=True),
            threading.Thread(target=_pump_server, daemon=True),
        ]
        if not stderr_fd_supported and proc.stderr is not None:
            def _pump_stderr() -> None:
                assert proc.stderr is not None
                for line in proc.stderr:
                    err_out.write(line)
                    err_out.flush()

            threads.append(threading.Thread(target=_pump_stderr, daemon=True))

        for t in threads:
            t.start()

        exit_code = proc.wait()
        for t in threads[1:]:
            t.join(timeout=5.0)
        threads[0].join(timeout=1.0)
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass

        if emit_stats:
            err_out.write(self.stats.format_summary() + "\n")
            err_out.flush()
        return exit_code
