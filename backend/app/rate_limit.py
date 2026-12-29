"""Thread-safe in-memory sliding-window rate limiter (zero external dependencies)."""

from __future__ import annotations

import threading
import time
from collections import deque


class RateLimiter:
    """Limits requests per key within a rolling time window."""

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self._max_requests = max(1, max_requests)
        self._window = max(1, window_seconds)
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self._max_requests:
                retry_after = max(1, int(self._window - (now - bucket[0])) + 1)
                return False, retry_after
            bucket.append(now)
            # Opportunistic cleanup to bound memory growth
            if len(self._buckets) > 2048:
                stale_keys = [k for k, b in self._buckets.items() if not b or b[-1] <= cutoff]
                for stale in stale_keys:
                    self._buckets.pop(stale, None)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
