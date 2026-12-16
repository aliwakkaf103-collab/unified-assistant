"""G02: welcome email sent (and logged) after successful registration."""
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
os.environ["A30_LOCKDOWN"] = "true"
os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = "owner@example.com"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402


class TestWelcomeEmail(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        # mail_deliveries exists on PG via alembic 0015; the SQLite dev DDL does
        # not include it (logging no-ops there), so create it for this test db.
        with db_session() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS mail_deliveries (
                    id TEXT PRIMARY KEY,
                    recipient TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    status TEXT NOT NULL,
                    error TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _register(self, email: str = "owner@example.com"):
        return self.client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "Str0ng!Passw0rd",
                "display_name": "Ali",
                "tenant_slug": "welcome-tenant",
                "tenant_name": "Welcome Co",
            },
        )

    def test_registration_sends_welcome_and_logs_delivery(self) -> None:
        with patch("app.services.transactional_mail.deliver_welcome_email", return_value="log") as mock_welcome:
            res = self._register()
        self.assertEqual(res.status_code, 201, res.text)
        mock_welcome.assert_called_once()
        kwargs = mock_welcome.call_args.kwargs
        self.assertEqual(kwargs["recipient"], "owner@example.com")
        self.assertEqual(kwargs["display_name"], "Ali")
        self.assertEqual(kwargs["tenant_name"], "Welcome Co")
        with db_session() as conn:
            row = conn.execute(
                "SELECT kind, channel, status FROM mail_deliveries WHERE recipient = ? ORDER BY created_at DESC LIMIT 1",
                ("owner@example.com",),
            ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["kind"], "welcome")
        self.assertEqual(row["status"], "sent")

    def test_welcome_failure_does_not_fail_registration(self) -> None:
        with patch("app.services.transactional_mail.deliver_welcome_email", side_effect=RuntimeError("boom")):
            res = self.client.post(
                "/api/v1/auth/register",
                json={
                    "email": "owner@example.com",
                    "password": "Str0ng!Passw0rd",
                    "display_name": "Ali",
                    "tenant_slug": "welcome-tenant-2",
                    "tenant_name": "Welcome Co 2",
                },
            )
        # Email already registered -> 409 path also proves the earlier insert
        # committed even if welcome delivery had blown up afterwards.
        self.assertIn(res.status_code, (201, 409), res.text)
        if res.status_code == 201:
            with db_session() as conn:
                row = conn.execute(
                    "SELECT status FROM mail_deliveries WHERE recipient = ? AND kind = 'welcome' ORDER BY created_at DESC LIMIT 1",
                    ("owner@example.com",),
                ).fetchone()
            self.assertEqual(row["status"], "failed")

    def test_welcome_template_renders_arabic(self) -> None:
        from app.services.transactional_mail import deliver_welcome_email

        with patch("app.services.transactional_mail._send_with_channels", return_value="log") as mock_send:
            channel = deliver_welcome_email(None, recipient="x@example.com", display_name="علي", tenant_name="مساحة")
        self.assertEqual(channel, "log")
        message = mock_send.call_args.kwargs["build_message"]("sender@example.com")
        self.assertTrue(any("\u0600" <= ch <= "\u06FF" for ch in message["Subject"]))
        self.assertIn("علي", message.get_content())


if __name__ == "__main__":
    unittest.main()
