"""Thread-safe TTL cache with in-flight request coalescing (singleflight)."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Callable, Generic, Hashable, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class CacheStats:
    """Counters describing cache and coalescing efficiency."""

    hits: int
    misses: int
    coalesced: int
    loads: int
    entries: int


class _InFlight(Generic[T]):
    __slots__ = ("done", "has_error", "error", "value")

    def __init__(self) -> None:
        self.done = threading.Event()
        self.has_error = False
        self.error: BaseException | None = None
        self.value: T | None = None


class CoalescingCache(Generic[T]):
    """Bounded TTL cache where concurrent misses for the same key share one load.

    The loader executes outside the cache lock so unrelated keys are never blocked.
    Failed loads are propagated to all waiting callers and are not cached.
    """

    def __init__(
        self,
        ttl_seconds: float = 2.5,
        max_entries: int = 256,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds < 0:
            raise ValueError("ttl_seconds must be non-negative")
        if max_entries <= 0:
            raise ValueError("max_entries must be positive")
        self._ttl = ttl_seconds
        self._max_entries = max_entries
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: OrderedDict[Hashable, tuple[float, T]] = OrderedDict()
        self._inflight: dict[Hashable, _InFlight[T]] = {}
        self._hits = 0
        self._misses = 0
        self._coalesced = 0
        self._loads = 0

    def get_or_load(self, key: Hashable, loader: Callable[[], T]) -> T:
        """Return cached value for `key`, coalesce an active load, or invoke `loader`."""
        flight: _InFlight[T] | None = None
        leader = False

        with self._lock:
            now = self._clock()
            cached = self._entries.get(key)
            if cached is not None:
                expires_at, value = cached
                if now < expires_at:
                    self._entries.move_to_end(key)
                    self._hits += 1
                    return value
                self._entries.pop(key, None)

            existing = self._inflight.get(key)
            if existing is not None:
                self._coalesced += 1
                flight = existing
            else:
                self._misses += 1
                self._loads += 1
                flight = _InFlight()
                self._inflight[key] = flight
                leader = True

        if not leader:
            flight.done.wait()
            if flight.has_error and flight.error is not None:
                raise flight.error
            return flight.value  # type: ignore[return-value]

        try:
            result = loader()
        except BaseException as exc:
            with self._lock:
                self._inflight.pop(key, None)
                flight.error = exc
                flight.has_error = True
                flight.done.set()
            raise

        with self._lock:
            self._inflight.pop(key, None)
            if self._ttl > 0:
                self._entries[key] = (self._clock() + self._ttl, result)
                self._entries.move_to_end(key)
                while len(self._entries) > self._max_entries:
                    self._entries.popitem(last=False)
            flight.value = result
            flight.done.set()
        return result

    def invalidate(self, key: Hashable | None = None) -> None:
        """Remove one cached key or clear all cached entries."""
        with self._lock:
            if key is None:
                self._entries.clear()
            else:
                self._entries.pop(key, None)

    def stats(self) -> CacheStats:
        """Return a snapshot of cache counters."""
        with self._lock:
            return CacheStats(
                hits=self._hits,
                misses=self._misses,
                coalesced=self._coalesced,
                loads=self._loads,
                entries=len(self._entries),
            )
