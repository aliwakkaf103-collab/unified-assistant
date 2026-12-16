"""B7: every credential-guessing surface must throttle, in every environment (not only production)."""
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
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"
_ENV = ("DATABASE_URL", "APP_ENV", "A30_LOCKDOWN")

from fastapi.testclient import TestClient  # noqa: E402
from app import rate_limit  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402


def _reset_all() -> None:
    for name in (
        "auth_rate_limiter",
        "api_rate_limiter",
        "login_email_limiter",
        "password_reset_request_limiter",
        "password_reset_confirm_limiter",
    ):
        getattr(rate_limit, name).reset()


class TestAuthThrottles(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved = {k: os.environ.get(k) for k in _ENV}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["APP_ENV"] = "development"
        os.environ["A30_LOCKDOWN"] = "false"
        init_db(_DB_URL)

    @classmethod
    def tearDownClass(cls) -> None:
        _reset_all()
        for k, v in cls._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def setUp(self) -> None:
        _reset_all()
        self.client = TestClient(app, raise_server_exceptions=False)

    def _hammer(self, path: str, body_for, n: int):
        statuses = []
        for i in range(n):
            r = self.client.post(path, json=body_for(i))
            statuses.append(r.status_code)
            if r.status_code == 429:
                self.assertIn("Retry-After", r.headers)
                self.assertEqual(r.json()["error"]["code"], "RATE_LIMITED")
        return statuses

    def test_password_login_throttled_per_ip_even_with_rotating_emails(self):
        statuses = self._hammer("/api/v1/auth/session", lambda i: {"email": f"nobody{i}@example.test", "password": "Wrong-Pass-123!"}, 30)
        self.assertEqual(statuses[0], 401)
        self.assertIn(429, statuses)

    def test_password_login_throttled_per_email_even_across_requests(self):
        statuses = self._hammer("/api/v1/auth/session", lambda i: {"email": "victim@example.test", "password": f"Wrong-Pass-{i}!"}, 15)
        self.assertIn(429, statuses)
        self.assertNotIn(200, statuses)

    def test_register_is_throttled(self):
        body = lambda i: {"email": f"reg{i}@example.test", "password": "x", "display_name": "n", "tenant_name": "t", "tenant_slug": f"s{i}"}  # noqa: E731
        self.assertIn(429, self._hammer("/api/v1/auth/register", body, 30))

    def test_password_reset_request_is_throttled(self):
        self.assertIn(429, self._hammer("/api/v1/auth/password-reset/request", lambda i: {"email": f"r{i}@example.test"}, 30))

    def test_password_reset_confirm_guessing_is_throttled(self):
        body = lambda i: {"token": f"guess-{i}-" + "a" * 40, "password": "Strong-Orchid-Reset-2026!", "password_confirmation": "Strong-Orchid-Reset-2026!"}  # noqa: E731
        statuses = self._hammer("/api/v1/auth/password-reset/confirm", body, 15)
        self.assertEqual(statuses[0], 400)
        self.assertIn(429, statuses)
        self.assertNotIn(200, statuses)


if __name__ == "__main__":
    unittest.main()
