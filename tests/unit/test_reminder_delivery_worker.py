"""Worker reminder cadence: due reminders route to Telegram links or notification rows. Synthetic."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers", "packages/persona", "packages/jobs"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from app.db import db_session, init_db  # noqa: E402
from app.telegram_channel import TelegramDelivery  # noqa: E402
from app.unified_reminders import UnifiedReminderStore  # noqa: E402
from worker.main import run_reminder_delivery_safely  # noqa: E402

NOW = "2026-12-12T00:00:00Z"


class TestReminderDeliveryWorker(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        with db_session() as c:
            for t in ("ta", "tb"):
                c.execute("INSERT INTO tenants (id, slug, name, created_at, updated_at) VALUES (?, ?, ?, ?, ?)", (t, t, t, NOW, NOW))
                c.execute("INSERT INTO users (id, email, display_name, password_hash, created_at, updated_at) VALUES (?, ?, 'u', 'x', ?, ?)",
                          (f"u-{t}", f"{t}@example.test", NOW, NOW))
            c.execute("INSERT INTO telegram_links (id, tenant_id, user_id, chat_id, created_at) VALUES ('l1', 'ta', 'u-ta', '555', ?)", (NOW,))

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

    def test_linked_user_gets_telegram_unlinked_gets_notification(self) -> None:
        now = time.time()
        with db_session() as c:
            UnifiedReminderStore(c, "ta", "u-ta").add(0, "اشرب مي", now - 5)
            UnifiedReminderStore(c, "tb", "u-tb").add(0, "راجع التقرير", now - 5)
        tg_sent: list[tuple[str, str]] = []
        def send(cid, text):
            tg_sent.append((cid, text))
            return TelegramDelivery.DELIVERED

        with mock.patch("app.telegram_channel.send_telegram_message", send):
            delivered = run_reminder_delivery_safely()
        self.assertEqual(delivered, 2)
        self.assertEqual(tg_sent, [("555", "⏰ تذكير: اشرب مي")])
        with db_session() as c:
            notif = c.execute("SELECT notification_type, title, body FROM notifications WHERE tenant_id = 'tb' AND user_id = 'u-tb'").fetchone()
            self.assertIsNotNone(notif)
            self.assertEqual(notif["notification_type"], "reminder")
            self.assertIn("راجع التقرير", notif["body"])
            remaining = c.execute("SELECT COUNT(*) AS n FROM user_reminders WHERE sent = 0").fetchone()["n"]
            self.assertEqual(int(remaining), 0)


if __name__ == "__main__":
    unittest.main()
