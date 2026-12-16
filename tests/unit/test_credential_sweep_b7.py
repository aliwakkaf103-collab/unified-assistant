"""Expired credential sweep: only rows expired beyond the margin go; fresh, recently expired and unexpired rows stay."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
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

from app.db import db_session, init_db, utc_now  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from app.services.credential_sweep import sweep_expired_credentials  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sessions_common import PW, login, register  # noqa: E402


class TestCredentialSweep(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = {k: os.environ.get(k) for k in ("DATABASE_URL", "A30_LOCKDOWN_ALLOWED_EMAILS")}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = "swpowner@example.test"
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        register(cls.client, "swpowner")
        cls.sess = login(app, "swpowner@example.test")
        me = cls.client.get("/api/v1/me", headers=cls.sess["h"]).json()["data"]
        cls.tid = me["active_tenant_id"]
        cls.uid = me["user"]["id"]
        with db_session() as conn:
            conn.set_user_context(cls.uid)
            conn.execute("UPDATE users SET access_tier = 'super_admin' WHERE id = ?", (cls.uid,))
        with db_session(tenant_id=cls.tid) as conn:  # RLS on PG hides projects without tenant context
            conn.set_user_context(cls.uid)
            cls.pid = conn.execute("SELECT id FROM projects WHERE tenant_id = ? LIMIT 1", (cls.tid,)).fetchone()["id"]

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        for k, v in cls._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _iso(self, days: float) -> str:
        return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat().replace("+00:00", "Z")

    def test_only_rows_expired_beyond_margin_are_deleted(self) -> None:
        old, recent, future = self._iso(-40), self._iso(-2), self._iso(5)
        ids = {k: str(uuid4()) for k in ("old", "recent", "future")}
        with db_session() as conn:
            conn.set_tenant_context(self.tid)
            for key, exp in (("old", old), ("recent", recent), ("future", future)):
                conn.execute(
                    "INSERT INTO refresh_tokens (id, tenant_id, user_id, token_hash, family_id, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (ids[key], self.tid, self.uid, f"h-{ids[key]}", str(uuid4()), exp, utc_now()),
                )
                conn.execute(
                    "INSERT INTO idempotency_records (id, tenant_id, idempotency_key, method, path, request_hash, response_status, response_body, expires_at, created_at) VALUES (?, ?, ?, 'POST', '/x', 'r', 200, '{}', ?, ?)",
                    (str(uuid4()), self.tid, f"k-{key}-{ids[key]}", exp, utc_now()),
                )
            conn.execute(
                "INSERT INTO email_login_codes (id, email, code_hash, expires_at, created_at) VALUES (?, 'old@x.test', 'h', ?, ?)",
                (str(uuid4()), old, utc_now()),
            )
            conn.execute(
                "INSERT INTO email_login_codes (id, email, code_hash, expires_at, created_at) VALUES (?, 'new@x.test', 'h', ?, ?)",
                (str(uuid4()), recent, utc_now()),
            )
        dry = sweep_expired_credentials(dry_run=True)
        self.assertTrue(dry["dry_run"])
        self.assertGreaterEqual(dry["deleted"]["refresh_tokens"], 1)
        with db_session() as conn:
            conn.set_tenant_context(self.tid)
            self.assertIsNotNone(conn.execute("SELECT id FROM refresh_tokens WHERE id = ?", (ids["old"],)).fetchone(), "dry run deletes nothing")
        report = sweep_expired_credentials(dry_run=False)
        self.assertGreaterEqual(report["total"], 3)
        with db_session() as conn:
            conn.set_tenant_context(self.tid)
            got = {k for k, v in ids.items() if conn.execute("SELECT id FROM refresh_tokens WHERE id = ?", (v,)).fetchone()}
            self.assertEqual(got, {"recent", "future"})
            idem = conn.execute("SELECT COUNT(*) AS n FROM idempotency_records WHERE idempotency_key LIKE ?", ("k-old-%",)).fetchone()["n"]
            self.assertEqual(int(idem), 0)
            self.assertEqual(int(conn.execute("SELECT COUNT(*) AS n FROM idempotency_records WHERE idempotency_key LIKE ?", ("k-recent-%",)).fetchone()["n"]), 1)
            emails = {r["email"] for r in conn.execute("SELECT email FROM email_login_codes").fetchall()}
            self.assertNotIn("old@x.test", emails)
            self.assertIn("new@x.test", emails)

    def test_margin_has_a_floor_of_one_day(self) -> None:
        self.assertEqual(sweep_expired_credentials(dry_run=True, margin_days=0)["margin_days"], 1)


if __name__ == "__main__":
    unittest.main()
