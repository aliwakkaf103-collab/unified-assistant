"""auto-curate sweep must process candidates in bounded batches.

Found 2026-12-03: POST /api/v1/memory/auto-curate loaded EVERY queued
candidate and ran full curation (embedding load + decide + audit + outbox)
for each inside one request. A tenant with a large review queue would hold
the request open for an unbounded time. The sweep is now capped at 50
candidates per call (LIMIT 51 probe) and reports has_more so the caller can
page through the queue in bounded batches.
"""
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
from app.rate_limit import auth_rate_limiter  # noqa: E402


class TestAutoCurateBatchCap(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        res = cls.client.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        assert res.status_code == 200, res.text
        cls.hdrs = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_batch_capped_at_50_with_has_more(self) -> None:
        # Seed 55 conflicting candidates (same subject, different content ->
        # they stay in review as 'candidate' until swept).
        for i in range(55):
            res = self.client.post(
                "/api/v1/memory/items",
                json={
                    "subject": f"batch-subj-{i}",
                    "memory_type": "semantic",
                    "category": "fact",
                    "content": "sensitive maybe-conflicting note",
                    "sensitivity": "restricted",
                    "source": "test",
                },
                headers=self.hdrs,
            )
            self.assertIn(res.status_code, (200, 201), res.text)
        res = self.client.post("/api/v1/memory/auto-curate", headers=self.hdrs)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertLessEqual(data["processed"], 50)
        self.assertIn("has_more", data)
        self.assertTrue(data["has_more"], f"expected has_more with >50 queued, got {data}")

    def test_capped_batches_do_not_starve_queue_tail(self) -> None:
        # The 55 restricted items above stay candidates (kept in review), so
        # the queue never drains; the guarantee is that successive capped
        # sweeps rotate (ORDER BY updated_at ASC; kept items get bumped) and
        # every candidate is processed across two sweeps, not the same 50
        # forever.
        res1 = self.client.post("/api/v1/memory/auto-curate", headers=self.hdrs)
        self.assertEqual(res1.status_code, 200, res1.text)
        ids1 = {i["id"] for i in res1.json()["data"]["items"]}
        res2 = self.client.post("/api/v1/memory/auto-curate", headers=self.hdrs)
        self.assertEqual(res2.status_code, 200, res2.text)
        ids2 = {i["id"] for i in res2.json()["data"]["items"]}
        self.assertGreater(len(ids1 | ids2), len(ids1), "second sweep processed the same batch — queue tail starved")
        self.assertGreaterEqual(len(ids1 | ids2), 55)


if __name__ == "__main__":
    unittest.main()
