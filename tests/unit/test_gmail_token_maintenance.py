"""G01: gmail token maintenance job (refresh + expiry/failure alerts)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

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

from app.db import db_session, init_db  # noqa: E402
from app.helpers import utc_after, utc_now  # noqa: E402
from app.services import gmail_token_maintenance as gm  # noqa: E402


class TestGmailTokenMaintenance(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        with db_session() as conn:
            row = conn.execute("SELECT id FROM tenants WHERE slug = 'default'").fetchone()
            cls.tenant_id = row["id"]
            u = conn.execute("SELECT id FROM users WHERE email = 'owner@ai-platform.local'").fetchone()
            cls.user_id = u["id"]

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def setUp(self) -> None:
        with db_session(tenant_id=self.tenant_id) as conn:
            conn.execute("DELETE FROM oauth_tokens")
            conn.execute("DELETE FROM notifications")

    def _add_token(self, *, expires_at: str | None, refresh: bool = True, created_at: str | None = None) -> str:
        token_id = str(uuid4())
        connection_id = str(uuid4())
        with db_session(tenant_id=self.tenant_id) as conn:
            conn.execute(
                """
                INSERT INTO tool_connections (id, tenant_id, project_id, provider, name, credential_ref, scopes, status, last_rotated_at, created_at, updated_at)
                VALUES (?, ?, NULL, 'google', 'gmail', 'vault:test', '["gmail.send"]', 'active', NULL, ?, ?)
                """,
                (connection_id, self.tenant_id, utc_now(), utc_now()),
            )
            conn.execute(
                """
                INSERT INTO oauth_tokens (id, tenant_id, user_id, connection_id, provider, access_token_enc, refresh_token_enc, scopes, expires_at, rotated_at, revoked_at, created_at)
                VALUES (?, ?, ?, ?, 'google', 'enc-access', ?, '["gmail.send"]', ?, NULL, NULL, ?)
                """,
                (token_id, self.tenant_id, self.user_id, connection_id, "enc-refresh" if refresh else None, expires_at, created_at or utc_now()),
            )
        return token_id

    def _notifications(self) -> list:
        with db_session(tenant_id=self.tenant_id) as conn:
            return conn.execute(
                "SELECT notification_type, title, payload FROM notifications WHERE user_id = ?",
                (self.user_id,),
            ).fetchall()

    def test_expired_token_is_refreshed(self) -> None:
        self._add_token(expires_at=utc_after(hours=-1))
        with patch("app.services.transactional_mail._refresh_gmail_token", return_value="new-token"):
            stats = gm.run_gmail_token_maintenance()
        self.assertEqual(stats["scanned"], 1)
        self.assertEqual(stats["refreshed"], 1)
        self.assertEqual(self._notifications(), [])

    def test_failed_refresh_alerts_once_daily(self) -> None:
        self._add_token(expires_at=utc_after(hours=-2))
        with patch("app.services.transactional_mail._refresh_gmail_token", return_value=None):
            stats1 = gm.run_gmail_token_maintenance()
            stats2 = gm.run_gmail_token_maintenance()
        self.assertEqual(stats1["refresh_failed"], 1)
        self.assertEqual(stats1["failure_alerts"], 1)
        # deduped: second run same day does not re-notify
        self.assertEqual(stats2["failure_alerts"], 0)
        notes = self._notifications()
        self.assertEqual(len(notes), 1)
        self.assertIn("re-authentication", notes[0]["title"])

    def test_fresh_consent_with_short_access_token_does_not_alert(self) -> None:
        self._add_token(expires_at=utc_after(hours=12))
        stats = gm.run_gmail_token_maintenance(warn_days=2)
        self.assertEqual(stats["expiry_alerts"], 0)

    def test_expiring_soon_alerts(self) -> None:
        self._add_token(expires_at=utc_after(hours=12), created_at=utc_after(hours=-144))
        stats = gm.run_gmail_token_maintenance(warn_days=2)
        self.assertEqual(stats["expiry_alerts"], 1)
        self.assertIn("expiring soon", self._notifications()[0]["title"])

    def test_healthy_token_is_quiet(self) -> None:
        self._add_token(expires_at=utc_after(hours=72))
        stats = gm.run_gmail_token_maintenance()
        self.assertEqual(stats, {"scanned": 1, "refreshed": 0, "refresh_failed": 0, "expiry_alerts": 0, "failure_alerts": 0})
        self.assertEqual(self._notifications(), [])

    def test_expired_without_refresh_token_alerts(self) -> None:
        self._add_token(expires_at=utc_after(hours=-1), refresh=False)
        stats = gm.run_gmail_token_maintenance(warn_days=2)
        # no refresh possible: treated as expiring -> expiry warning path
        self.assertEqual(stats["refreshed"], 0)
        self.assertGreaterEqual(stats["expiry_alerts"] + stats["failure_alerts"], 1)


if __name__ == "__main__":
    unittest.main()
