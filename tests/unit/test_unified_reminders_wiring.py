"""Unified reminders: creation, listing, cancel, snooze and delivery through the shared stack.

Synthetic identities; free-text model parse is stubbed where used; delivery
uses a stub sender. No network, no loop, no credentials.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers", "packages/persona", "packages/helpers", "packages/jobs"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402
from jobs.reminders import Reminders  # noqa: E402


class TestUnifiedReminders(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "unify-reminders"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Xq9#mZ2vL8pWfT4!",
                "display_name": "Rem",
                "tenant_name": "Rem WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Xq9#mZ2vL8pWfT4!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        with db_session() as c:
            cls.tenant_id = str(c.execute("SELECT id FROM tenants WHERE slug = ?", (slug,)).fetchone()["id"])
            cls.user_id = str(c.execute("SELECT id FROM users WHERE email = ?", (f"{slug}@example.test",)).fetchone()["id"])

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _post(self, text: str) -> dict:
        c = self.client
        projects = c.get("/api/v1/projects", headers=self.headers).json()["data"]["items"]
        conv = c.post("/api/v1/conversations", json={"project_id": projects[0]["id"], "title": "t"}, headers=self.headers)
        self.assertEqual(conv.status_code, 201, conv.text)
        posted = c.post(f"/api/v1/conversations/{conv.json()['data']['id']}/messages", json={"content": text}, headers=self.headers)
        self.assertEqual(posted.status_code, 202, posted.text)
        return posted.json()["data"]

    def _rows(self) -> list[dict]:
        with db_session() as c:
            return [dict(r) for r in c.execute(
                "SELECT task, repeat, sent FROM user_reminders WHERE tenant_id = ? AND user_id = ? ORDER BY due",
                (self.tenant_id, self.user_id),
            ).fetchall()]

    def test_interval_reminder_saves_without_model(self) -> None:
        data = self._post("ذكّرني كل ساعتين اشرب مي")
        self.assertIn("كل ساعتين", data["reply_content"])
        rows = [r for r in self._rows() if r["repeat"] == "every:120" and r["sent"] == 0]
        self.assertEqual(len(rows), 1)
        self.assertIn("اشرب مي", rows[0]["task"])

    def test_list_and_cancel_recurring(self) -> None:
        listed = self._post("شو التذكيرات المتكررة؟")
        self.assertIn("اشرب مي", listed["reply_content"])
        canceled = self._post("الغي التذكيرات المتكررة")
        self.assertIn("ألغيت 1", canceled["reply_content"])
        self.assertEqual([r for r in self._rows() if r["sent"] == 0 and r["repeat"]], [])

    def test_bare_request_asks_without_saving(self) -> None:
        before = len(self._rows())
        data = self._post("ذكّرني بكرا")
        self.assertIn("ذكّرك بشو؟", data["reply_content"])
        self.assertEqual(len(self._rows()), before, "a bare request must not save an invented task")

    def test_free_text_one_shot_via_model_parse(self) -> None:
        from jobs.reminders import ParsedReminder

        parsed = ParsedReminder(is_reminder=True, task="اتصل بالدكتور", due_iso="2099-01-01T09:00:00+03:00", repeat="")
        with mock.patch("app.unified_reminders._StructuredRouter.complete_structured", return_value=parsed):
            data = self._post("ذكّرني بكرا الساعة ٩ الصبح اتصل بالدكتور")
        self.assertIn("اتصل بالدكتور", data["reply_content"])
        rows = [r for r in self._rows() if "اتصل بالدكتور" in r["task"] and r["sent"] == 0]
        self.assertEqual(len(rows), 1)

    def test_delivery_and_snooze(self) -> None:
        import time

        from app.unified_reminders import UnifiedReminderStore

        with db_session() as c:
            store = UnifiedReminderStore(c, self.tenant_id, self.user_id)
            reminders = Reminders(store, None, clock=time.time)
            rid = store.add(0, "اشرب مي", time.time() - 10)
            sent: list[tuple] = []
            delivered = __import__("asyncio").run(reminders.deliver_due(lambda chat, text: sent.append((chat, text)) or _async_none()))
            self.assertEqual(delivered, 1)
            self.assertTrue(any("اشرب مي" in t for _c, t in sent))
            # Snooze references the fired reminder deterministically.
            out = __import__("asyncio").run(reminders.try_handle(0, "ذكرني بعد 10 دقايق"))
            self.assertIn("اشرب مي", out)
            pend = store.pending()
            self.assertTrue(any("اشرب مي" in r[2] for r in pend))


async def _async_none() -> None:
    return None


if __name__ == "__main__":
    unittest.main()
