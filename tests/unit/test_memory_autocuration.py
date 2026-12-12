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
os.environ["A30_MEMORY_AUTOCURATE"] = "true"
os.environ["A30_LOCKDOWN"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402


class TestMemoryAutoCuration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)
        res = cls.client.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        assert res.status_code == 200, res.text
        cls.hdrs = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _create(self, subject: str, content: str, **kw):
        payload = {"subject": subject, "memory_type": "semantic", "category": "fact", "content": content, "source": "test"}
        payload.update(kw)
        return self.client.post("/api/v1/memory/items", json=payload, headers=self.hdrs)

    def test_01_clear_fact_auto_promotes(self) -> None:
        res = self._create("hobby", "Ali enjoys evening walks along the Barada river")
        self.assertEqual(res.status_code, 201)
        data = res.json()["data"]
        self.assertEqual(data["status"], "active")
        self.assertEqual(data["auto_curation"]["decision"], "promote")

    def test_02_exact_duplicate_not_recreated(self) -> None:
        res = self._create("hobby", "Ali enjoys evening walks along the Barada river")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["data"]["duplicate"])

    def test_03_near_duplicate_rejected(self) -> None:
        # Identical wording under a different subject is a semantic duplicate.
        res = self._create("leisure", "Ali enjoys evening walks along the Barada river")
        self.assertEqual(res.status_code, 201)
        data = res.json()["data"]
        self.assertEqual(data["status"], "rejected")
        self.assertEqual(data["auto_curation"]["reason"], "near-duplicate-of-active")

    def test_04_conflict_stays_in_review(self) -> None:
        res = self._create("hobby", "Ali hates evening walks and never takes them")
        self.assertEqual(res.status_code, 201)
        data = res.json()["data"]
        self.assertEqual(data["status"], "candidate")
        self.assertEqual(data["auto_curation"]["decision"], "review")
        self.assertEqual(data["auto_curation"]["reason"], "conflict-with-active")
        self.assertTrue(data["conflict_with_id"])

    def test_05_low_confidence_stays_in_review(self) -> None:
        res = self._create("maybe-fact", "Ali might possibly consider learning chess one day", confidence=0.3)
        self.assertEqual(res.status_code, 201)
        data = res.json()["data"]
        self.assertEqual(data["status"], "candidate")
        self.assertEqual(data["auto_curation"]["reason"], "low-confidence")

    def test_06_sensitive_stays_in_review(self) -> None:
        res = self._create("health-note", "Ali mentioned a private health appointment on Friday", sensitivity="confidential")
        self.assertEqual(res.status_code, 201)
        data = res.json()["data"]
        self.assertEqual(data["status"], "candidate")
        self.assertEqual(data["auto_curation"]["reason"], "sensitive")

    def test_07_noise_rejected(self) -> None:
        res = self._create("filler", "ok")
        self.assertEqual(res.status_code, 201)
        data = res.json()["data"]
        self.assertEqual(data["status"], "rejected")
        self.assertEqual(data["auto_curation"]["reason"], "noise")

    def test_08_sweep_endpoint_processes_queue(self) -> None:
        res = self.client.post("/api/v1/memory/auto-curate", headers=self.hdrs)
        self.assertEqual(res.status_code, 200)
        data = res.json()["data"]
        # The conflict and low-confidence and sensitive items remain queued.
        self.assertGreaterEqual(data["kept"], 3)
        for item in data["items"]:
            self.assertIn(item["decision"], ("promote", "review", "reject"))

    def test_09_owner_can_still_override(self) -> None:
        # Ali's review path is untouched: reject a promoted item manually.
        search = self.client.get("/api/v1/memory/search?subject=hobby", headers=self.hdrs)
        items = search.json()["data"]["items"]
        promoted = next(i for i in items if i["content"].startswith("Ali enjoys"))
        res = self.client.post(
            f"/api/v1/memory/items/{promoted['id']}/approve", json={"decision": "rejected"}, headers=self.hdrs
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["data"]["status"], "rejected")


if __name__ == "__main__":
    unittest.main()
