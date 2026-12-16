"""Sliding-window limiter semantics and the general API 429 path. The auth-route 429 was
covered; the window expiry, per-key isolation, per-call limit override, and the
staging/production-only API limiter (with the health-probe exemption) were not."""
from __future__ import annotations

import dataclasses
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient  # noqa: E402
from app import rate_limit  # noqa: E402
import app.main as main_mod  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import SlidingWindowRateLimiter, api_rate_limiter  # noqa: E402


class TestSlidingWindow(unittest.TestCase):
    def test_blocks_at_limit_and_reports_retry_after(self) -> None:
        lim = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        with mock.patch.object(rate_limit.time, "monotonic", return_value=1000.0):
            self.assertEqual(lim.allow("k"), (True, 0))
            self.assertEqual(lim.allow("k"), (True, 0))
        with mock.patch.object(rate_limit.time, "monotonic", return_value=1010.0):
            ok, retry = lim.allow("k")
        self.assertFalse(ok)
        self.assertEqual(retry, 50)

    def test_window_expiry_frees_capacity(self) -> None:
        lim = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
        with mock.patch.object(rate_limit.time, "monotonic", return_value=0.0):
            self.assertTrue(lim.allow("k")[0])
        with mock.patch.object(rate_limit.time, "monotonic", return_value=59.0):
            self.assertFalse(lim.allow("k")[0])
        with mock.patch.object(rate_limit.time, "monotonic", return_value=60.5):
            self.assertTrue(lim.allow("k")[0])

    def test_keys_are_isolated_and_blocked_calls_do_not_extend_the_window(self) -> None:
        lim = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
        with mock.patch.object(rate_limit.time, "monotonic", return_value=0.0):
            self.assertTrue(lim.allow("a")[0])
            self.assertTrue(lim.allow("b")[0])
        with mock.patch.object(rate_limit.time, "monotonic", return_value=30.0):
            self.assertFalse(lim.allow("a")[0])  # rejected hits are not recorded
        with mock.patch.object(rate_limit.time, "monotonic", return_value=61.0):
            self.assertTrue(lim.allow("a")[0])

    def test_per_call_limit_overrides_default_and_retry_after_is_at_least_one(self) -> None:
        lim = SlidingWindowRateLimiter(max_requests=100, window_seconds=60)
        with mock.patch.object(rate_limit.time, "monotonic", return_value=0.0):
            self.assertTrue(lim.allow("k", limit=1)[0])
        with mock.patch.object(rate_limit.time, "monotonic", return_value=59.9999):
            ok, retry = lim.allow("k", limit=1)
        self.assertFalse(ok)
        self.assertGreaterEqual(retry, 1)

    def test_reset_clears_every_bucket(self) -> None:
        lim = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
        lim.allow("k")
        self.assertFalse(lim.allow("k")[0])
        lim.reset()
        self.assertTrue(lim.allow("k")[0])


class TestApiRateLimitMiddleware(unittest.TestCase):
    def setUp(self) -> None:
        api_rate_limiter.reset()
        self._max = api_rate_limiter.max_requests
        self._orig_settings = main_mod.settings
        self.client = TestClient(app, raise_server_exceptions=False)

    def tearDown(self) -> None:
        api_rate_limiter.max_requests = self._max
        main_mod.settings = self._orig_settings
        api_rate_limiter.reset()

    def test_api_limiter_returns_429_envelope_in_production(self) -> None:
        main_mod.settings = dataclasses.replace(self._orig_settings, app_env="production")
        api_rate_limiter.max_requests = 3
        statuses = [self.client.get("/api/v1/public/status").status_code for _ in range(3)]
        self.assertEqual(statuses, [200, 200, 200])
        r = self.client.get("/api/v1/public/status")
        self.assertEqual(r.status_code, 429, r.text)
        self.assertEqual(r.json()["error"]["code"], "RATE_LIMITED")
        self.assertGreaterEqual(int(r.headers["Retry-After"]), 1)
        self.assertIn("request_id", r.json()["meta"])

    def test_health_probes_are_exempt_even_when_limit_is_exhausted(self) -> None:
        main_mod.settings = dataclasses.replace(self._orig_settings, app_env="production")
        api_rate_limiter.max_requests = 1
        self.assertEqual(self.client.get("/api/v1/public/status").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/public/status").status_code, 429)
        for path in ("/api/v1/health/live", "/api/v1/health/ready"):
            for _ in range(3):
                self.assertEqual(self.client.get(path).status_code, 200, path)

    def test_api_limiter_is_off_in_development(self) -> None:
        main_mod.settings = dataclasses.replace(self._orig_settings, app_env="development")
        api_rate_limiter.max_requests = 1
        for _ in range(5):
            self.assertEqual(self.client.get("/api/v1/public/status").status_code, 200)


if __name__ == "__main__":
    unittest.main()
