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
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"
os.environ["A30_LOCKDOWN"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter, password_reset_request_limiter  # noqa: E402

OWNER_EMAIL = "owner@ai-platform.local"


class TestEmailCodeCooldown(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def setUp(self) -> None:
        password_reset_request_limiter.reset()
        auth_rate_limiter.reset()
        with db_session() as conn:
            conn.execute("DELETE FROM email_login_codes WHERE email = ?", (OWNER_EMAIL,))

    def _request(self) -> tuple[int, int]:
        with patch("app.auth_api.deliver_login_code", return_value="log") as deliver:
            res = self.client.post("/api/v1/auth/email-code/request", json={"email": OWNER_EMAIL})
        return res.status_code, deliver.call_count

    def _live_codes(self) -> int:
        with db_session() as conn:
            rows = conn.execute(
                "SELECT id FROM email_login_codes WHERE email = ? AND consumed_at IS NULL", (OWNER_EMAIL,)
            ).fetchall()
        return len(rows)

    def test_second_request_inside_cooldown_sends_nothing_new(self) -> None:
        self.assertEqual(self._request()[0], 202)
        with db_session() as conn:
            first = conn.execute("SELECT id FROM email_login_codes WHERE email = ?", (OWNER_EMAIL,)).fetchone()["id"]
        status, calls = self._request()
        self.assertEqual(status, 202)
        self.assertEqual(calls, 0)
        with db_session() as conn:
            rows = conn.execute(
                "SELECT id FROM email_login_codes WHERE email = ? AND consumed_at IS NULL", (OWNER_EMAIL,)
            ).fetchall()
        self.assertEqual([r["id"] for r in rows], [first])

    def test_request_after_cooldown_issues_new_code(self) -> None:
        self._request()
        with db_session() as conn:
            conn.execute(
                "UPDATE email_login_codes SET created_at = ? WHERE email = ?",
                ("2000-01-01T00:00:00Z", OWNER_EMAIL),
            )
        status, calls = self._request()
        self.assertEqual(status, 202)
        self.assertEqual(calls, 1)
        self.assertEqual(self._live_codes(), 1)

    def test_response_stays_generic_during_cooldown(self) -> None:
        with patch("app.auth_api.deliver_login_code", return_value="log"):
            a = self.client.post("/api/v1/auth/email-code/request", json={"email": OWNER_EMAIL})
            b = self.client.post("/api/v1/auth/email-code/request", json={"email": OWNER_EMAIL})
        self.assertEqual(a.json()["data"], b.json()["data"])


if __name__ == "__main__":
    unittest.main()
