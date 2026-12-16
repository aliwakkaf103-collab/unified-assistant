"""Cursor pagination must not skip rows: the cursor was the next page's first
row while the comparison is strict (< / >), so every row that supplied a
cursor was skipped on the following page. All list endpoints now cursor on the
current page's last row."""
from __future__ import annotations

import os
import sys
import tempfile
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


class TestCursorPagination(unittest.TestCase):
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
                "email": "cursor@example.test",
                "password": "Strong-Chat-Password-2026!",
                "display_name": "Cursor",
                "tenant_name": "Cursor WS",
                "tenant_slug": "cursor-ws",
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": "cursor@example.test", "password": "Strong-Chat-Password-2026!"})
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

    def _walk(self, url: str) -> list[dict]:
        seen: list[dict] = []
        for _ in range(50):
            r = self.client.get(url, headers=self.headers)
            self.assertEqual(r.status_code, 200, r.text)
            data = r.json()["data"]
            seen.extend(data.get("items", []))
            nxt = data.get("next_cursor")
            if not nxt:
                return seen
            joiner = "&" if "?" in url else "?"
            base = url.split("&cursor=")[0]
            url = f"{base}{joiner}cursor={nxt}"
        self.fail("pagination did not terminate")

    def test_projects_pagination_covers_all(self) -> None:
        made = []
        for i in range(3):
            r = self.client.post("/api/v1/projects", json={"key": f"cursor-p{i}", "name": f"CP{i}", "description": ""}, headers=self.headers)
            self.assertEqual(r.status_code, 201, r.text)
            made.append(r.json()["data"]["id"])
        items = self._walk("/api/v1/projects?limit=1")
        ids = [i["id"] for i in items]
        for pid in made:
            self.assertIn(pid, ids)
        self.assertEqual(len(ids), len(set(ids)), f"dupes across pages: {ids}")

    def test_projects_pagination_asc_covers_all(self) -> None:
        made = []
        for i in range(3):
            r = self.client.post("/api/v1/projects", json={"key": f"cursor-a{i}", "name": f"CA{i}", "description": ""}, headers=self.headers)
            self.assertEqual(r.status_code, 201, r.text)
            made.append(r.json()["data"]["id"])
        items = self._walk("/api/v1/projects?limit=1&sort_order=asc")
        ids = [i["id"] for i in items]
        for pid in made:
            self.assertIn(pid, ids)
        self.assertEqual(len(ids), len(set(ids)), f"dupes across asc pages: {ids}")


if __name__ == "__main__":
    unittest.main()
