"""Unified due-reminder delivery pass: tenant scoping, routing, claim holds. Synthetic."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers", "packages/persona", "packages/jobs"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from app.db import db_session, init_db  # noqa: E402
from app.unified_reminders import UnifiedReminderStore, deliver_due_reminders  # noqa: E402

NOW = "2026-12-12T00:00:00Z"


class TestDueWorker(unittest.TestCase):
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

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

    def test_due_pass_routes_per_tenant_and_marks_sent(self) -> None:
        sent: list[tuple[str, str, str]] = []

        async def send(tenant_id: str, user_id: str, text: str) -> None:
            sent.append((tenant_id, user_id, text))

        now = time.time()
        with db_session() as c:
            for t, task, due in (("ta", "اشرب مي", now - 5), ("tb", "ادفع الفاتورة", now - 5), ("tb", "بعدين", now + 3600)):
                UnifiedReminderStore(c, t, f"u-{t}").add(0, task, due)
        n = deliver_due_reminders(send)
        self.assertEqual(n, 2)
        by_tenant = {t: txt for t, _u, txt in sent}
        self.assertIn("اشرب مي", by_tenant["ta"])
        self.assertIn("ادفع الفاتورة", by_tenant["tb"])
        self.assertNotIn("بعدين", str(sent), "future reminders must not fire")
        with db_session() as c:
            remaining = [dict(r) for r in c.execute("SELECT task FROM user_reminders WHERE sent = 0").fetchall()]
        self.assertEqual([r["task"] for r in remaining], ["بعدين"])

    def test_no_due_means_no_calls(self) -> None:
        sent: list[tuple] = []

        async def send(t, u, text):
            sent.append((t, u, text))

        self.assertEqual(deliver_due_reminders(send), 0)
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
