"""B10: weekly security digest generator."""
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
from app.services import security_digest as sd  # noqa: E402


class TestWeeklySecurityDigest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        with db_session() as conn:
            cls.tenant_id = conn.execute("SELECT id FROM tenants WHERE slug = 'default'").fetchone()["id"]
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS mail_deliveries (
                    id TEXT PRIMARY KEY, recipient TEXT NOT NULL, kind TEXT NOT NULL,
                    channel TEXT NOT NULL, status TEXT NOT NULL, error TEXT, created_at TEXT NOT NULL
                )
                """
            )

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _seed_signals(self) -> None:
        with db_session(tenant_id=self.tenant_id) as conn:
            asset = str(uuid4())
            owner = conn.execute("SELECT id FROM users WHERE email = 'owner@ai-platform.local'").fetchone()["id"]
            conn.execute(
                """
                INSERT INTO authorized_assets (id, tenant_id, asset_type, identifier, display_name, owner_id, authorization_proof, scope_notes, status, authorized_until, created_at, updated_at)
                VALUES (?, ?, 'server', 'asset-1', 'asset', ?, 'proof', '', 'active', ?, ?, ?)
                """,
                (asset, self.tenant_id, owner, utc_after(hours=24 * 365), utc_now(), utc_now()),
            )
            conn.execute(
                "INSERT INTO security_incidents (id, tenant_id, asset_id, title, severity, status, summary, created_at, updated_at) VALUES (?, ?, ?, 'inc', 'critical', 'detected', 's', ?, ?)",
                (str(uuid4()), self.tenant_id, asset, utc_now(), utc_now()),
            )
            conn.execute(
                "INSERT INTO security_incidents (id, tenant_id, asset_id, title, severity, status, summary, created_at, updated_at) VALUES (?, ?, ?, 'old', 'low', 'closed', 's', ?, ?)",
                (str(uuid4()), self.tenant_id, asset, utc_after(hours=-24 * 30), utc_after(hours=-24 * 30)),
            )
            conn.execute(
                "INSERT INTO audit_events (id, tenant_id, actor_type, actor_id, action, resource_type, resource_id, outcome, occurred_at) VALUES (?, ?, 'user', ?, 'auth.session.created', 'session', ?, 'failed', ?)",
                (str(uuid4()), self.tenant_id, str(uuid4()), str(uuid4()), utc_now()),
            )
        with db_session() as conn:
            conn.execute(
                "INSERT INTO mail_deliveries (id, recipient, kind, channel, status, error, created_at) VALUES (?, 'x@y.z', 'login_code', 'none', 'failed', 'x', ?)",
                (str(uuid4()), utc_now()),
            )

    def test_digest_aggregates_last_7_days(self) -> None:
        self._seed_signals()
        digest = sd.build_weekly_digest()
        stats = digest["stats"]
        self.assertGreaterEqual(stats["tenants"], 1)
        self.assertEqual(stats["incidents_new"], 1)  # 30-day-old incident excluded
        self.assertEqual(stats["incidents_critical_high"], 1)
        self.assertGreaterEqual(stats["auth_failures"], 1)
        self.assertEqual(stats["mail_failures"], 1)
        self.assertIn("weekly security digest", digest["subject"])
        self.assertIn("New SOC incidents: 1", digest["body"])

    def test_send_uses_cascade_and_logs_delivery(self) -> None:
        with patch("app.services.transactional_mail._send_with_channels", return_value="log") as mock_send:
            result = sd.send_weekly_digest(recipient="owner@example.com")
        self.assertEqual(result["channel"], "log")
        self.assertIsNone(result["error"])
        self.assertEqual(mock_send.call_args.kwargs["kind"], "security_digest")
        with db_session() as conn:
            row = conn.execute(
                "SELECT kind, status FROM mail_deliveries WHERE recipient = 'owner@example.com' ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        self.assertEqual(row["kind"], "security_digest")
        self.assertEqual(row["status"], "sent")

    def test_send_never_raises_when_blocked(self) -> None:
        from app.services.transactional_mail import MailRateLimitedError

        with patch("app.services.transactional_mail._send_with_channels", side_effect=MailRateLimitedError("cap")):
            result = sd.send_weekly_digest(recipient="owner@example.com")
        self.assertEqual(result["channel"], "none")
        self.assertIn("cap", result["error"])


if __name__ == "__main__":
    unittest.main()
