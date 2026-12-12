"""Unified daily brief: subscribe/cancel via chat, due delivery with sections. Synthetic; no network."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers", "packages/persona", "packages/helpers", "packages/jobs"):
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


class _Section:
    def __init__(self, text: str):
        self._text = text

    async def answer(self, _text: str) -> str:
        return self._text


class _Gold:
    async def try_handle(self, _chat_id: int, _text: str) -> str:
        return "الذهب: 100$"


class TestUnifiedBrief(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "unify-brief"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": f"{slug}@example.test", "password": "Xq9#mZ2vL8pWfT4!", "display_name": "B", "tenant_name": "B WS", "tenant_slug": slug},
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

    def _post(self, text: str) -> str:
        c = self.client
        projects = c.get("/api/v1/projects", headers=self.headers).json()["data"]["items"]
        conv = c.post("/api/v1/conversations", json={"project_id": projects[0]["id"], "title": "t"}, headers=self.headers)
        self.assertEqual(conv.status_code, 201, conv.text)
        posted = c.post(f"/api/v1/conversations/{conv.json()['data']['id']}/messages", json={"content": text}, headers=self.headers)
        self.assertEqual(posted.status_code, 202, posted.text)
        return posted.json()["data"]["reply_content"]

    def test_subscribe_and_cancel(self) -> None:
        out = self._post("ملخص يومي الساعة 8 الصبح")
        self.assertIn("كل يوم", out)
        with db_session() as c:
            row = c.execute("SELECT hhmm FROM user_briefs WHERE tenant_id = ? AND user_id = ?", (self.tenant_id, self.user_id)).fetchone()
        self.assertIsNotNone(row)
        out = self._post("الغي الملخص")
        self.assertIn("ألغيت", out)
        with db_session() as c:
            row = c.execute("SELECT hhmm FROM user_briefs WHERE tenant_id = ? AND user_id = ?", (self.tenant_id, self.user_id)).fetchone()
        self.assertIsNone(row)

    def test_due_delivery_sends_once_and_marks(self) -> None:
        from app.unified_brief import UnifiedBriefStore, deliver_due_briefs

        with db_session() as c:
            UnifiedBriefStore(c, self.tenant_id, self.user_id).set(0, "00:00")
        sent: list[tuple[str, str, str]] = []

        async def send(t: str, u: str, text: str) -> None:
            sent.append((t, u, text))

        n = deliver_due_briefs(send, weather=_Section("صافي 21°"), prayer=_Section("الفجر 5:05"), gold=_Gold())
        self.assertEqual(n, 1)
        self.assertEqual(sent[0][0:2], (self.tenant_id, self.user_id))
        body = sent[0][2]
        self.assertIn("صافي 21°", body)
        self.assertIn("الفجر 5:05", body)
        self.assertIn("الذهب: 100$", body)
        self.assertIn("ملخصك", body)
        # Marked: a second pass the same day sends nothing.
        self.assertEqual(deliver_due_briefs(send, weather=_Section("x"), prayer=_Section("y"), gold=_Gold()), 0)
        self.assertEqual(len(sent), 1)


if __name__ == "__main__":
    unittest.main()
