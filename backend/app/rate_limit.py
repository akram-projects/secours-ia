"""In-process sliding-window rate limiter (defense-in-depth behind Nginx)."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from threading import Lock


class SlidingWindowLimiter:
    """Thread-safe per-client sliding-window rate limiter with bounded memory."""

    def __init__(
        self,
        *,
        general_rpm: int = 0,
        session_create_rpm: int = 0,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 4096,
    ) -> None:
        self.general_rpm = general_rpm
        self.session_create_rpm = session_create_rpm
        self.window_seconds = window_seconds
        self.clock = clock
        self.max_keys = max_keys
        self._lock = Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = {}

    def allow(self, client_key: str, *, bucket: str) -> bool:
        limit = self.session_create_rpm if bucket == 'session_create' else self.general_rpm
        if limit <= 0:
            return True
        now = self.clock()
        cutoff = now - self.window_seconds
        key = (bucket, client_key)
        with self._lock:
            if len(self._buckets) >= self.max_keys and key not in self._buckets:
                self._prune(cutoff)
            events = self._buckets.get(key)
            if events is None:
                events = deque()
                self._buckets[key] = events
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                return False
            events.append(now)
            return True

    def _prune(self, cutoff: float) -> None:
        stale = [k for k, q in self._buckets.items() if not q or q[-1] <= cutoff]
        for k in stale:
            del self._buckets[k]
        if len(self._buckets) >= self.max_keys:
            # Drop oldest bucket deterministically if memory cap is reached.
            oldest = next(iter(self._buckets))
            del self._buckets[oldest]
