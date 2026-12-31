"""Unit tests for thread-safe TTL caching and in-flight coalescing."""

from __future__ import annotations

import threading
import time
import unittest

from mcp_delta import CoalescingCache


class CoalescingCacheTest(unittest.TestCase):
    def test_ttl_hit_and_expiry(self) -> None:
        now = [100.0]
        calls = [0]
        cache: CoalescingCache[str] = CoalescingCache(
            ttl_seconds=2.5,
            clock=lambda: now[0],
        )

        def load() -> str:
            calls[0] += 1
            return f"v{calls[0]}"

        self.assertEqual(cache.get_or_load("k", load), "v1")
        now[0] = 102.0
        self.assertEqual(cache.get_or_load("k", load), "v1")
        now[0] = 102.6
        self.assertEqual(cache.get_or_load("k", load), "v2")

        stats = cache.stats()
        self.assertEqual(stats.hits, 1)
        self.assertEqual(stats.misses, 2)
        self.assertEqual(stats.loads, 2)
        self.assertEqual(stats.coalesced, 0)

    def test_concurrent_misses_coalesce_to_single_load(self) -> None:
        workers = 8
        barrier = threading.Barrier(workers)
        calls = [0]
        call_lock = threading.Lock()
        results: list[int] = []
        res_lock = threading.Lock()
        cache: CoalescingCache[int] = CoalescingCache(ttl_seconds=5.0)

        def slow_loader() -> int:
            with call_lock:
                calls[0] += 1
            time.sleep(0.08)
            return 42

        def worker() -> None:
            barrier.wait()
            val = cache.get_or_load("shared", slow_loader)
            with res_lock:
                results.append(val)

        threads = [threading.Thread(target=worker) for _ in range(workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

        self.assertEqual(results, [42] * workers)
        self.assertEqual(calls[0], 1)
        stats = cache.stats()
        self.assertEqual(stats.loads, 1)
        self.assertEqual(stats.coalesced, workers - 1)

    def test_failed_load_propagates_and_is_not_cached(self) -> None:
        attempts = [0]
        cache: CoalescingCache[str] = CoalescingCache(ttl_seconds=5.0)

        def flaky() -> str:
            attempts[0] += 1
            if attempts[0] == 1:
                raise RuntimeError("boom")
            return "recovered"

        with self.assertRaisesRegex(RuntimeError, "boom"):
            cache.get_or_load("x", flaky)

        self.assertEqual(cache.get_or_load("x", flaky), "recovered")
        self.assertEqual(attempts[0], 2)

    def test_invalidate_clears_entry(self) -> None:
        calls = [0]
        cache: CoalescingCache[int] = CoalescingCache(ttl_seconds=60.0)

        def load() -> int:
            calls[0] += 1
            return calls[0]

        self.assertEqual(cache.get_or_load("a", load), 1)
        cache.invalidate("a")
        self.assertEqual(cache.get_or_load("a", load), 2)
        cache.invalidate()
        self.assertEqual(cache.stats().entries, 0)


if __name__ == "__main__":
    unittest.main()
