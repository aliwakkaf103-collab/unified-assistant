"""G03: password-reset mail routes through the shared transactional cascade
(owner Gmail connection first, SMTP fallback), not SMTP-only."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/contracts"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

os.environ.setdefault("APP_ENV", "development")

from app.services import transactional_mail as tm  # noqa: E402


class TestPasswordResetGmailChannel(unittest.TestCase):
    def test_gmail_channel_used_when_owner_connection_exists(self) -> None:
        sent = {}

        def fake_send(token, message):
            sent["message"] = message
            return True

        with patch.object(tm, "_gmail_connection_token", return_value="tok"), \
             patch.object(tm, "owner_gmail_token", return_value=None), \
             patch.object(tm, "_send_via_gmail_api", side_effect=fake_send), \
             patch.dict(os.environ, {"A30_MAIL_FROM": "owner@example.com", "SMTP_HOST": "", "PUBLIC_APP_URL": "https://app.example.test"}):
            channel = tm.deliver_password_reset(
                object(),  # non-None conn so the in-conn token lookup path runs
                recipient="user@example.com",
                display_name="Ali",
                reset_url="https://app.example.test/#reset?token=abc123",
            )
        self.assertEqual(channel, "gmail")
        message = sent["message"]
        self.assertEqual(message["To"], "user@example.com")
        self.assertEqual(message["From"], "owner@example.com")
        self.assertIn("https://app.example.test/#reset?token=abc123", message.get_content())
        self.assertIn("Reset your A30 AI Executive password", message["Subject"])

    def test_log_channel_in_development_without_any_config(self) -> None:
        with patch.object(tm, "_gmail_connection_token", return_value=None), \
             patch.object(tm, "owner_gmail_token", return_value=None), \
             patch.dict(os.environ, {"SMTP_HOST": "", "SMTP_FROM_EMAIL": "", "PUBLIC_APP_URL": ""}):
            channel = tm.deliver_password_reset(
                None, recipient="user@example.com", display_name="", reset_url="https://x/#reset?token=t"
            )
        self.assertEqual(channel, "log")

    def test_reset_delivery_configured_reflects_channels(self) -> None:
        with patch.object(tm, "owner_gmail_token", return_value="tok"), \
             patch.dict(os.environ, {"SMTP_HOST": "", "SMTP_FROM_EMAIL": "", "PUBLIC_APP_URL": ""}):
            self.assertTrue(tm.reset_delivery_configured())
        with patch.object(tm, "owner_gmail_token", return_value=None), \
             patch.dict(os.environ, {"SMTP_HOST": "", "SMTP_FROM_EMAIL": "", "PUBLIC_APP_URL": ""}):
            self.assertFalse(tm.reset_delivery_configured())
        with patch.object(tm, "owner_gmail_token", return_value=None), \
             patch.dict(
                 os.environ,
                 {
                     "SMTP_HOST": "smtp.example.test",
                     "SMTP_FROM_EMAIL": "no-reply@example.test",
                     "PUBLIC_APP_URL": "https://app.example.test",
                 },
             ):
            self.assertTrue(tm.reset_delivery_configured())

    def test_strict_raises_in_production_without_channel(self) -> None:
        with patch.object(tm, "_gmail_connection_token", return_value=None), \
             patch.object(tm, "owner_gmail_token", return_value=None), \
             patch.dict(os.environ, {"SMTP_HOST": "", "SMTP_FROM_EMAIL": "", "PUBLIC_APP_URL": "", "APP_ENV": "production"}):
            with self.assertRaises(RuntimeError):
                tm.deliver_password_reset(
                    None, recipient="user@example.com", display_name="", reset_url="https://x/#reset?token=t"
                )


if __name__ == "__main__":
    unittest.main()
