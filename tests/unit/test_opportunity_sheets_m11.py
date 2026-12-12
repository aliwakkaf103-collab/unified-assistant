"""M11 slice 4: saved opportunity sheets (SQLite path)."""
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


class TestSheets(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.c = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

    def _h(self, email, pw):
        r = self.c.post("/api/v1/auth/session", json={"email": email, "password": pw})
        return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}

    def test_save_list_delete_and_tenant_isolation(self) -> None:
        h = self._h("owner@ai-platform.local", "Admin123!")
        body = {"title": "Idea A", "criteria": [{"name": "demand", "score": 4}, {"name": "risk", "score": 1}]}
        r = self.c.post("/api/v1/opportunities", json=body, headers=h)
        self.assertEqual(r.status_code, 201)
        sid = r.json()["data"]["id"]
        items = self.c.get("/api/v1/opportunities", headers=h).json()["data"]["items"]
        self.assertEqual([i["id"] for i in items], [sid])
        other = self._h("user@acme.local", "Acme123!")
        self.assertEqual(self.c.get("/api/v1/opportunities", headers=other).json()["data"]["items"], [])
        self.assertEqual(self.c.delete(f"/api/v1/opportunities/{sid}", headers=other).status_code, 404)
        self.assertEqual(self.c.delete(f"/api/v1/opportunities/{sid}", headers=h).status_code, 200)
        self.assertEqual(self.c.get("/api/v1/opportunities", headers=h).json()["data"]["items"], [])


if __name__ == "__main__":
    unittest.main()
