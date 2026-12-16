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


class TestMemoryLifecycleP3(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _login(self, email: str, password: str) -> dict[str, str]:
        res = self.client.post("/api/v1/auth/session", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200)
        return {"Authorization": f"Bearer {res.json()['data']['access_token']}"}

    def test_classification_conflict_update_delete_and_tenant_isolation(self) -> None:
        owner_hdrs = self._login("owner@ai-platform.local", "Admin123!")
        acme_hdrs = self._login("user@acme.local", "Acme123!")

        # 1. Create and activate first preference memory
        m1 = self.client.post(
            "/api/v1/memory/items",
            json={"subject": "ui_lang", "memory_type": "profile", "category": "preference", "content": "Arabic RTL default", "source": "settings"},
            headers=owner_hdrs,
        )
        self.assertEqual(m1.status_code, 201)
        m1_id = m1.json()["data"]["id"]
        self.client.post(f"/api/v1/memory/items/{m1_id}/approve", json={"decision": "active"}, headers=owner_hdrs)

        # 2. Conflicting memory on same subject+category flags conflict_with_id
        m2 = self.client.post(
            "/api/v1/memory/items",
            json={"subject": "ui_lang", "memory_type": "profile", "category": "preference", "content": "English LTR default", "source": "chat"},
            headers=owner_hdrs,
        )
        self.assertEqual(m2.status_code, 201)
        m2_id = m2.json()["data"]["id"]
        self.assertEqual(m2.json()["data"]["conflict_with_id"], m1_id)

        # 3. Resolve conflict & update content
        upd = self.client.patch(
            f"/api/v1/memory/items/{m2_id}",
            json={"content": "Arabic RTL with English terms", "resolve_conflict": True, "confidence": 0.95},
            headers=owner_hdrs,
        )
        self.assertEqual(upd.status_code, 200)

        # 4. Cross-tenant isolation: acme cannot see or delete owner's memory
        acme_srch = self.client.get("/api/v1/knowledge/search?query=Arabic+RTL", headers=acme_hdrs)
        self.assertEqual(acme_srch.status_code, 200)
        self.assertFalse(any(i["id"] == m1_id for i in acme_srch.json()["data"]["items"]))
        self.assertEqual(self.client.delete(f"/api/v1/memory/items/{m1_id}", headers=acme_hdrs).status_code, 404)

        # 5. Owner deletes memory -> scrubbed and excluded from search
        self.assertEqual(self.client.delete(f"/api/v1/memory/items/{m1_id}", headers=owner_hdrs).status_code, 200)
        srch_after = self.client.get("/api/v1/knowledge/search?query=Arabic+RTL+default", headers=owner_hdrs)
        self.assertFalse(any(i["id"] == m1_id for i in srch_after.json()["data"]["items"]))


if __name__ == "__main__":
    unittest.main()
