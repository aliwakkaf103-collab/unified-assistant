from __future__ import annotations

from app.envutil import env_int
import os
import time
from collections import deque
from threading import Lock


class SlidingWindowRateLimiter:
    """Thread-safe sliding window rate limiter for API and auth endpoints."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = Lock()
        self._buckets: dict[str, deque[float]] = {}

    def allow(self, key: str, *, limit: int | None = None) -> tuple[bool, int]:
        effective_limit = limit if limit is not None else self.max_requests
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= effective_limit:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])))
                return False, retry_after
            bucket.append(now)
            # Evict idle keys: every distinct key used to leave an empty deque
            # behind forever, so the map grew unboundedly with unique callers.
            if len(self._buckets) > 10_000:
                stale = [k for k, b in self._buckets.items() if not b or b[-1] <= cutoff]
                for k in stale:
                    del self._buckets[k]
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


api_rate_limiter = SlidingWindowRateLimiter(
    max_requests=env_int("RATE_LIMIT_PER_MINUTE", 120),
    window_seconds=60,
)

auth_rate_limiter = SlidingWindowRateLimiter(
    max_requests=env_int("AUTH_RATE_LIMIT_PER_MINUTE", 20),
    window_seconds=60,
)

# Per-email login throttle: blunts credential stuffing that rotates source IPs
# (the per-IP auth limiter alone never trips). Counts every password-login
# attempt for the email, before the credential check, so it also caps
# user-enumeration timing probes.
login_email_limiter = SlidingWindowRateLimiter(
    max_requests=env_int("LOGIN_EMAIL_RATE_LIMIT_PER_MINUTE", 10),
    window_seconds=60,
)

password_reset_request_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=900)
password_reset_confirm_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=900)
