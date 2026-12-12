"""QA seed script inserts and removes only its own notifications."""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from uuid import uuid4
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

from app.db import db_session, init_db  # noqa: E402

spec = importlib.util.spec_from_file_location("seed_qa", ROOT_DIR / "scripts/seed_qa_notifications.py")
seed_qa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed_qa)

EMAIL = "owner@ai-platform.local"


class TestSeedQaNotifications(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])

    @classmethod
    def tearDownClass(cls) -> None:
        os.unlink(TEST_DB_FILE.name)

    def _count(self, like: str) -> int:
        with db_session() as conn:
            return conn.execute("SELECT COUNT(*) AS c FROM notifications WHERE CAST(payload AS TEXT) LIKE ?", (like,)).fetchone()["c"]

    def test_seed_then_remove_only_touches_seeded_rows(self) -> None:
        with db_session() as conn:
            uid = conn.execute("SELECT id FROM users WHERE email = ?", (EMAIL,)).fetchone()["id"]
            tid = conn.execute("SELECT tenant_id FROM tenant_memberships WHERE user_id = ?", (uid,)).fetchone()["tenant_id"]
            keep_id = str(uuid4())
            conn.execute(
                "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, read_at, created_at) "
                "VALUES (?, ?, ?, 'system', 'real', 'real', '{}', NULL, '2026-01-01T00:00:00Z')", (keep_id, tid, uid))
        self.assertEqual(seed_qa.seed(EMAIL), 3)
        self.assertEqual(self._count('%"qa_seed": true%'), 3)
        self.assertEqual(seed_qa.seed(EMAIL, remove=True), 3)
        self.assertEqual(self._count('%"qa_seed": true%'), 0)
        with db_session() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) AS c FROM notifications WHERE id = ?", (keep_id,)).fetchone()["c"], 1)

    def test_unknown_user_exits(self) -> None:
        with self.assertRaises(SystemExit):
            seed_qa.seed("nobody@example.com")


if __name__ == "__main__":
    unittest.main()
