"""Conversation list must order and paginate by recent activity, not creation.

Found by chat-UX probing: SQL paging used created_at while only the fetched
page was re-sorted by last_message_at, so an active old conversation was stuck
on a later page. post_message now bumps conversations.updated_at and the list
orders/paginates on it."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402


class TestConversationActivityOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": "conv-order@example.test",
                "password": "Strong-Chat-Password-2026!",
                "display_name": "Order",
                "tenant_name": "Order WS",
                "tenant_slug": "conv-order",
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": "conv-order@example.test", "password": "Strong-Chat-Password-2026!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _project(self) -> str:
        projects = self.client.get("/api/v1/projects", headers=self.headers).json()["data"]["items"]
        self.assertTrue(projects)
        return projects[0]["id"]

    def _conv(self, pid: str, title: str) -> str:
        r = self.client.post("/api/v1/conversations", json={"project_id": pid, "title": title}, headers=self.headers)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def _ids(self, url: str) -> list[str]:
        r = self.client.get(url, headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()["data"]
        items = data.get("items", data) if isinstance(data, dict) else data
        return [i["id"] for i in items]

    def test_recently_messaged_conversation_rises(self) -> None:
        pid = self._project()
        older = self._conv(pid, "older")
        newer = self._conv(pid, "newer")
        # newest creation is first before any messages
        first_page = self._ids(f"/api/v1/conversations?project_id={pid}")
        self.assertEqual(first_page[:2], [newer, older])
        # message the older one; it must rise above the newer
        time.sleep(0.01)  # distinct microsecond timestamps
        r = self.client.post(f"/api/v1/conversations/{older}/messages", json={"content": "bump"}, headers=self.headers)
        self.assertEqual(r.status_code, 202, r.text)
        after = self._ids(f"/api/v1/conversations?project_id={pid}")
        self.assertEqual(after[0], older, f"active conversation did not rise: {after}")

    def test_cursor_pages_cover_all_without_dupes(self) -> None:
        pid = self._project()
        convs = [self._conv(pid, f"c{i}") for i in range(3)]
        seen: list[str] = []
        url = f"/api/v1/conversations?project_id={pid}&limit=1"
        for _ in range(10):
            r = self.client.get(url, headers=self.headers)
            self.assertEqual(r.status_code, 200, r.text)
            data = r.json()["data"]
            items = data.get("items", [])
            seen.extend(i["id"] for i in items)
            nxt = data.get("next_cursor")
            if not nxt:
                break
            url = f"/api/v1/conversations?project_id={pid}&limit=1&cursor={nxt}"
        for cid in convs:
            self.assertIn(cid, seen)
        self.assertEqual(len(seen), len(set(seen)), f"duplicate rows across pages: {seen}")


if __name__ == "__main__":
    unittest.main()
