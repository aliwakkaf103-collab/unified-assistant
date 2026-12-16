"""P25: owner-only email-log filters and retry-failed (cap 20, welcome only, audit event)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db, db_session  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

OWNER_EMAIL = "owner@ai-platform.local"
_PW = "Strong-Admin-Matrix-2026!"
_ENV = ("DATABASE_URL", "A30_LOCKDOWN", "A30_LOCKDOWN_ALLOWED_EMAILS")


class TestEmailLogRetryP25(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved = {k: os.environ.get(k) for k in _ENV}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["A30_LOCKDOWN"] = "false"
        os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = OWNER_EMAIL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        res = cls.client.post("/api/v1/auth/session", json={"email": OWNER_EMAIL, "password": "Admin123!"})
        assert res.status_code == 200, res.text
        cls.owner = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}
        cls.client.post("/api/v1/auth/register", json={"email": "p25plain@example.test", "password": _PW, "display_name": "Plain", "tenant_name": "P25 WS", "tenant_slug": "p25-ws"})
        login = cls.client.post("/api/v1/auth/session", json={"email": "p25plain@example.test", "password": _PW})
        assert login.status_code == 200, login.text
        cls.plain = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        with db_session() as conn:
            conn.execute("DELETE FROM mail_deliveries")
            rows = [
                (str(uuid4()), "u1@example.test", "welcome", "none", "failed", "2026-11-01T10:00:00+00:00"),
                (str(uuid4()), "u2@example.test", "login_code", "none", "failed", "2026-11-02T10:00:00+00:00"),
                (str(uuid4()), "u3@example.test", "welcome", "gmail", "sent", "2026-11-03T10:00:00+00:00"),
            ]
            cls._welcome_failed_id = rows[0][0]
            for rid, rcpt, kind, ch, st, ts in rows:
                conn.execute(
                    "INSERT INTO mail_deliveries (id, recipient, kind, channel, status, error, created_at) VALUES (?,?,?,?,?,NULL,?)",
                    (rid, rcpt, kind, ch, st, ts),
                )

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        for k, v in cls._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_filters(self):
        g = lambda q: self.client.get(f"/api/v1/admin/email-log{q}", headers=self.owner)
        self.assertEqual(g("?status=failed").json()["data"]["count"], 2)
        self.assertEqual(g("?status=sent").json()["data"]["count"], 1)
        self.assertEqual(g("?date_from=2026-11-02&date_to=2026-11-02").json()["data"]["count"], 1)
        self.assertEqual(g("?date_to=2026-11-02").json()["data"]["count"], 2)
        self.assertEqual(g("?status=bogus").status_code, 422)
        self.assertEqual(g("?date_from=11/02/2026").status_code, 422)

    def test_non_owner_denied(self):
        self.assertEqual(self.client.get("/api/v1/admin/email-log?status=failed", headers=self.plain).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/admin/email-log/retry-failed", headers=self.plain).status_code, 403)

    def test_retry_failed_requeues_welcome_only_once_and_audits(self):
        with mock.patch("app.admin_api._deliver_welcome") as dw:
            r = self.client.post("/api/v1/admin/email-log/retry-failed", headers=self.owner)
            self.assertEqual(r.status_code, 202, r.text)
            d = r.json()["data"]
            self.assertEqual((d["queued"], d["skipped_not_retryable"], d["cap"]), (1, 1, 20))
            self.assertEqual(dw.call_count, 1)
            self.assertEqual(dw.call_args[0][0], "u1@example.test")
            again = self.client.post("/api/v1/admin/email-log/retry-failed", headers=self.owner).json()["data"]
            self.assertEqual(again["queued"], 0)
            self.assertEqual(dw.call_count, 1)
        with db_session() as conn:
            st = conn.execute("SELECT status FROM mail_deliveries WHERE id = ?", (self._welcome_failed_id,)).fetchone()["status"]
            self.assertEqual(st, "retried")
            n = conn.execute("SELECT COUNT(*) AS c FROM audit_events WHERE action = 'admin.email_log.retry_failed'").fetchone()["c"]
            self.assertGreaterEqual(n, 1)


if __name__ == "__main__":
    unittest.main()
