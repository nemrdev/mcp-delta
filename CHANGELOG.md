# Changelog

## 0.1.0 - 2026-12-31

- Added `DetailLevel`, `ProgressiveEnvelope`, `project_fields`, and `apply_budget` for tiered responses and deterministic UTF-8 JSON byte budgets.
- Added `DeltaTracker` and `DeltaResult` for thread-safe cursor-based state diffing with bounded history and expired-cursor fallback.
- Added `CoalescingCache` and `CacheStats` for thread-safe TTL caching with in-flight request coalescing.
- Added reproducible synthetic benchmark (`python -m mcp_delta.benchmark`).
