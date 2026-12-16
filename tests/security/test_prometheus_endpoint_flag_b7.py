"""B7/N2: /api/v1/metrics/prometheus is closed by default (authenticated session holding usage:read),
and A30_PROMETHEUS_PUBLIC=1 opens it for an internal scraper. Health endpoints are never affected."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"
_ENV = ("DATABASE_URL", "APP_ENV", "A30_LOCKDOWN", "A30_PROMETHEUS_PUBLIC")

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

PW = "Strong-Orchid-Charlie-2026!"


class TestPrometheusFlag(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved = {k: os.environ.get(k) for k in _ENV}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["APP_ENV"] = "development"
        os.environ["A30_LOCKDOWN"] = "false"
        os.environ.pop("A30_PROMETHEUS_PUBLIC", None)
        init_db(_DB_URL)
        api_rate_limiter.reset()
        auth_rate_limiter.reset()
        c = TestClient(app, raise_server_exceptions=False)
        r = c.post("/api/v1/auth/register", json={"email": "prom-owner@example.test", "password": PW,
                                                  "display_name": "prom", "tenant_name": "Prom WS",
                                                  "tenant_slug": "prom-ws"})
        assert r.status_code == 201, r.text
        r = c.post("/api/v1/auth/session", json={"email": "prom-owner@example.test", "password": PW})
        assert r.status_code == 200, r.text
        cls.auth = {"Authorization": f"Bearer {r.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        api_rate_limiter.reset()
        auth_rate_limiter.reset()
        for k, v in cls._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_closed_by_default_for_anonymous(self):
        os.environ.pop("A30_PROMETHEUS_PUBLIC", None)
        r = TestClient(app, raise_server_exceptions=False).get("/api/v1/metrics/prometheus")
        self.assertEqual(r.status_code, 401, r.text)

    def test_default_allows_session_with_usage_read(self):
        os.environ.pop("A30_PROMETHEUS_PUBLIC", None)
        r = TestClient(app, raise_server_exceptions=False).get("/api/v1/metrics/prometheus", headers=self.auth)
        self.assertEqual(r.status_code, 200, r.text)

    def test_explicit_public_flag_opens_it(self):
        with patch.dict(os.environ, {"A30_PROMETHEUS_PUBLIC": "1"}):
            r = TestClient(app, raise_server_exceptions=False).get("/api/v1/metrics/prometheus")
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIn("text/plain", r.headers.get("content-type", ""))

    def test_flag_zero_rejects_anonymous(self):
        with patch.dict(os.environ, {"A30_PROMETHEUS_PUBLIC": "0"}):
            r = TestClient(app, raise_server_exceptions=False).get("/api/v1/metrics/prometheus")
            self.assertEqual(r.status_code, 401, r.text)

    def test_flag_off_rejects_garbage_bearer(self):
        with patch.dict(os.environ, {"A30_PROMETHEUS_PUBLIC": "0"}):
            r = TestClient(app, raise_server_exceptions=False).get(
                "/api/v1/metrics/prometheus", headers={"Authorization": "Bearer not-a-token"})
            self.assertEqual(r.status_code, 401, r.text)

    def test_flag_off_allows_session_with_usage_read(self):
        # The registering user is the tenant admin, which holds usage:read.
        with patch.dict(os.environ, {"A30_PROMETHEUS_PUBLIC": "0"}):
            r = TestClient(app, raise_server_exceptions=False).get("/api/v1/metrics/prometheus", headers=self.auth)
            self.assertEqual(r.status_code, 200, r.text)

    def test_health_endpoints_never_gated(self):
        with patch.dict(os.environ, {"A30_PROMETHEUS_PUBLIC": "0"}):
            r = TestClient(app, raise_server_exceptions=False).get("/api/v1/health/live")
            self.assertEqual(r.status_code, 200, r.text)


if __name__ == "__main__":
    unittest.main()
