"""Email-code verify must be per-IP rate limited like password sign-in.

Found 2026-12-03: /api/v1/auth/email-code/verify had no IP throttle — only
the 5-attempts-per-code cap. An attacker could keep guessing 6-digit codes
across many target addresses without ever tripping a limiter, unlike
/api/v1/auth/session which goes through auth_rate_limiter. Verify now uses
the same limiter (key auth:<ip>).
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
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"
os.environ["A30_LOCKDOWN"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402


class TestEmailCodeVerifyLimit(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def setUp(self) -> None:
        auth_rate_limiter.reset()

    def test_verify_throttled_after_limit(self) -> None:
        # Default limit is 20 req/min per IP; the 21st verify attempt is 429
        # regardless of whether any code exists for the address.
        last = None
        for i in range(21):
            last = self.client.post(
                "/api/v1/auth/email-code/verify",
                json={"email": f"nobody-{i}@example.com", "code": "000000"},
            )
        self.assertIsNotNone(last)
        self.assertEqual(last.status_code, 429, last.text)
        self.assertEqual(last.json()["error"]["code"], "RATE_LIMITED")

    def test_under_limit_passes_through_to_code_check(self) -> None:
        res = self.client.post(
            "/api/v1/auth/email-code/verify",
            json={"email": "nobody@example.com", "code": "000000"},
        )
        self.assertEqual(res.status_code, 401, res.text)  # no such code, not 429


if __name__ == "__main__":
    unittest.main()
