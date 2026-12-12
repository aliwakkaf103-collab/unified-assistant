"""P12: GET /api/v1/memory/export serves the E03 export for the caller's tenant; the web button calls it."""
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


class TestMemoryExportRoute(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)
        res = cls.client.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        cls.h = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_requires_auth(self):
        self.assertEqual(TestClient(app).get("/api/v1/memory/export").status_code, 401)

    def test_exports_created_item_without_embedding(self):
        r = self.client.post(
            "/api/v1/memory/items",
            json={"subject": "p12", "memory_type": "profile", "category": "preference", "content": "export me please", "source": "t"},
            headers=self.h,
        )
        self.assertEqual(r.status_code, 201, r.text)
        r = self.client.get("/api/v1/memory/export", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()["data"]
        self.assertEqual(data["format"], "a30-memory-export/1")
        self.assertEqual(data["count"], len(data["items"]))
        self.assertIn("export me please", [i["content"] for i in data["items"]])
        self.assertTrue(all("embedding" not in i for i in data["items"]))

    def test_web_button_calls_export_endpoint(self):
        src = (ROOT_DIR / "apps/web/src/subscriber/SubscriberMemoryBrowser.tsx").read_text()
        self.assertIn('"/memory/export"', src)
        tr = (ROOT_DIR / "apps/web/src/i18n/translations.ts").read_text()
        self.assertEqual(tr.count("subMemoryExport:"), 2)


if __name__ == "__main__":
    unittest.main()
