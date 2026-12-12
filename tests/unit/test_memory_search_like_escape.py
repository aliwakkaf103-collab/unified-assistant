"""/memory/search `query` is a literal, case-insensitive substring match."""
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
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402


class TestMemorySearchLike(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)
        res = cls.client.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        cls.h = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}
        for i, text in enumerate(["Discount is 100% off", "Code 1000 items", "snake_case naming", "snakeXcase naming", "UPPER Mixed Text"]):
            r = cls.client.post(
                "/api/v1/memory/items",
                json={"subject": f"s{i}", "memory_type": "profile", "category": "preference", "content": text, "source": "t"},
                headers=cls.h,
            )
            assert r.status_code == 201, r.text

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _contents(self, q: str) -> list[str]:
        r = self.client.get("/api/v1/memory/search", params={"query": q}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        return sorted(i["content"] for i in r.json()["data"]["items"])

    def test_percent_is_literal(self):
        self.assertEqual(self._contents("100%"), ["Discount is 100% off"])

    def test_underscore_is_literal(self):
        self.assertEqual(self._contents("snake_case"), ["snake_case naming"])

    def test_case_insensitive(self):
        self.assertEqual(self._contents("upper mixed"), ["UPPER Mixed Text"])

    def test_backslash_does_not_break(self):
        self.assertEqual(self._contents("a\\b"), [])


if __name__ == "__main__":
    unittest.main()
