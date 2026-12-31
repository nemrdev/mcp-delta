# Changelog

## 0.2.0 - 2026-12-31

- Added `StdioDeltaProxy` and `ProxyStats` (`mcp_delta.proxy`) — zero-dependency JSON-RPC stdio proxy that diffs repeated MCP `tools/call` outputs, enforces optional UTF-8 byte caps, passes errors/`isError: true` untouched, and guarantees zero payload inflation.
- Added `mcp-delta` CLI (`wrap`, `diff`, `budget`, `bench`) and `python -m mcp_delta` entry point.
- Added cross-agent skill [`skills/mcp-delta/SKILL.md`](skills/mcp-delta/SKILL.md) for Claude Code, Codex, Cursor, and Antigravity.
- Added light/dark SVG wordmarks (`docs/assets/logo-light.svg`, `docs/assets/logo-dark.svg`) and expanded `README.md`.
- Added unit and real-subprocess pipe tests (`tests/test_proxy.py`, `tests/test_cli.py`).

## 0.1.1 - 2026-12-31

- Added PEP 561 `py.typed` marker and `Typing :: Typed` classifier for downstream type checkers.
- Updated `pyproject.toml` to PEP 639 (`setuptools>=77`, `license = "MIT"`, `license-files = ["LICENSE"]`, `package-data`, `Changelog` URL).
- Added runnable `examples/demo_agent_loop.py` and FastMCP drop-in `examples/fastmcp_server.py`.
- Updated `README.md` with PyPI badges, `pip install` / `uv add` commands, API reference table, and PyPI-safe absolute GitHub links.
- Hardened `.github/workflows/publish.yml` with `twine check --strict`, `py.typed` wheel verification, and clean-venv install smoke test for Trusted Publishing.
- Added packaging integrity tests (`tests/test_packaging.py`).

## 0.1.0 - 2026-12-31

- Added `DetailLevel`, `ProgressiveEnvelope`, `project_fields`, and `apply_budget` for tiered responses and deterministic UTF-8 JSON byte budgets.
- Added `DeltaTracker` and `DeltaResult` for thread-safe cursor-based state diffing with bounded history and expired-cursor fallback.
- Added `CoalescingCache` and `CacheStats` for thread-safe TTL caching with in-flight request coalescing.
- Added reproducible synthetic benchmark (`python -m mcp_delta.benchmark`).
