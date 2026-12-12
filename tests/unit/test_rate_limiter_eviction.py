"""Rate limiter evicts idle keys instead of growing forever.

Found 2026-12-03: SlidingWindowRateLimiter kept one dict entry per distinct
key (client IP, user id, tool pair) forever, even after every timestamp in
its window expired — a slow unbounded memory growth on long-lived processes
serving many distinct callers. Once the map exceeds 10k keys, idle entries
are now evicted on the next allow() pass.
"""
from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api",):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.rate_limit import SlidingWindowRateLimiter  # noqa: E402


class TestEviction(unittest.TestCase):
    def test_idle_keys_evicted_over_threshold(self):
        rl = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        # 10,001 distinct keys, each making one request "two minutes ago"
        old = time.monotonic() - 120
        for i in range(10_001):
            rl._buckets.setdefault(f"ip-{i}", __import__("collections").deque()).append(old)
        allowed, _ = rl.allow("new-caller")
        self.assertTrue(allowed)
        self.assertLess(len(rl._buckets), 100, f"idle buckets not evicted: {len(rl._buckets)} remain")
        self.assertIn("new-caller", rl._buckets)

    def test_active_keys_survive_eviction(self):
        rl = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        old = time.monotonic() - 120
        for i in range(10_001):
            rl._buckets.setdefault(f"ip-{i}", __import__("collections").deque()).append(old)
        rl._buckets.setdefault("busy", __import__("collections").deque()).append(time.monotonic())
        rl.allow("trigger")
        self.assertIn("busy", rl._buckets)

    def test_below_threshold_no_eviction(self):
        rl = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        old = time.monotonic() - 120
        for i in range(50):
            rl._buckets.setdefault(f"ip-{i}", __import__("collections").deque()).append(old)
        rl.allow("trigger")
        self.assertEqual(len(rl._buckets), 51)

    def test_limiting_still_works(self):
        rl = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        self.assertTrue(rl.allow("k")[0])
        self.assertTrue(rl.allow("k")[0])
        allowed, retry = rl.allow("k")
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry, 1)


if __name__ == "__main__":
    unittest.main()
