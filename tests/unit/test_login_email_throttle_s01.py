"""S01: password login is throttled per email, not only per client IP.

The per-IP auth limiter never trips when an attacker rotates IPs against one
account. The per-email limiter caps attempts on /api/v1/auth/session per email
with 429 + Retry-After, and leaves other emails (and under-limit logins) alone.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter, login_email_limiter  # noqa: E402

_PW = "Strong-Email-Throttle-2026!"


class TestLoginEmailThrottle(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        auth_rate_limiter.reset()
        cls.email = "throttled@example.test"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": cls.email, "password": _PW, "display_name": "T", "tenant_name": "T WS", "tenant_slug": "throttle-ws"},
        )
        assert reg.status_code == 201, reg.text

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        login_email_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def setUp(self) -> None:
        login_email_limiter.reset()
        self._max = login_email_limiter.max_requests
        login_email_limiter.max_requests = 3

    def tearDown(self) -> None:
        login_email_limiter.max_requests = self._max
        login_email_limiter.reset()

    def _login(self, email: str, password: str = "wrong-password"):
        return self.client.post("/api/v1/auth/session", json={"email": email, "password": password})

    def test_exceeding_per_email_limit_returns_429_with_retry_after(self) -> None:
        for _ in range(3):
            r = self._login(self.email)
            self.assertEqual(r.status_code, 401, r.text)
        r = self._login(self.email)
        self.assertEqual(r.status_code, 429, r.text)
        self.assertEqual(r.json()["error"]["code"], "RATE_LIMITED")
        self.assertGreaterEqual(int(r.headers["Retry-After"]), 1)
        self.assertIn("request_id", r.json()["meta"])

    def test_limit_is_per_email_other_emails_unaffected(self) -> None:
        for _ in range(3):
            self.assertEqual(self._login(self.email).status_code, 401)
        self.assertEqual(self._login(self.email).status_code, 429)
        other = self._login("someone-else@example.test")
        self.assertEqual(other.status_code, 401, other.text)

    def test_email_normalization_shares_one_bucket(self) -> None:
        self.assertEqual(self._login("  Throttled@Example.TEST ").status_code, 401)
        self.assertEqual(self._login(self.email).status_code, 401)
        self.assertEqual(self._login("THROTTLED@example.test").status_code, 401)
        self.assertEqual(self._login(self.email).status_code, 429)

    def test_valid_login_below_the_limit_still_succeeds(self) -> None:
        r = self._login(self.email, password=_PW)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("access_token", r.json()["data"])


if __name__ == "__main__":
    unittest.main()
