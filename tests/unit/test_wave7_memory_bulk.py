"""W27: bulk approve/reject for memory items.

One decision applied to many ids; missing/duplicate/already-decided items are
reported as skipped so the action is safe to retry after a partial failure.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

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
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-W7-Password-2026!"


def _register(client: TestClient, slug: str) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"{slug}@example.test", "password": _PW, "display_name": slug, "tenant_name": "W7 WS", "tenant_slug": slug},
    )
    assert reg.status_code == 201, reg.text
    login = client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


class TestMemoryBulkDecide(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.a = _register(cls.client, "w7-bulk-a")
        cls.b = _register(cls.client, "w7-bulk-b")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _item(self, subject: str, hdrs=None) -> str:
        r = self.client.post("/api/v1/memory/items", headers=hdrs or self.a, json={"subject": subject, "memory_type": "semantic", "content": f"c-{subject}", "source": "t"})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def test_bulk_approve_mixed_outcomes(self) -> None:
        i1, i2 = self._item("bulk-1"), self._item("bulk-2")
        ghost = str(uuid4())
        res = self.client.post("/api/v1/memory/items/bulk-decide", headers=self.a, json={"ids": [i1, i2, ghost, "not-a-uuid"], "decision": "active"})
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual(sorted(data["decided"]), sorted([i1, i2]))
        reasons = {s["id"]: s["reason"] for s in data["skipped"]}
        self.assertEqual(reasons[ghost], "not_found")
        self.assertEqual(reasons["not-a-uuid"], "invalid_id")
        # Retry: everything already decided, nothing breaks.
        again = self.client.post("/api/v1/memory/items/bulk-decide", headers=self.a, json={"ids": [i1, i2], "decision": "active"})
        self.assertEqual(again.status_code, 200, again.text)
        self.assertEqual(again.json()["data"]["decided"], [])
        self.assertEqual({s["reason"] for s in again.json()["data"]["skipped"]}, {"already_decided"})

    def test_bulk_reject_and_tenant_isolation(self) -> None:
        mine = self._item("bulk-reject")
        theirs = self._item("bulk-theirs", hdrs=self.b)
        res = self.client.post("/api/v1/memory/items/bulk-decide", headers=self.a, json={"ids": [mine, theirs], "decision": "rejected"})
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual(data["decided"], [mine])
        self.assertEqual(data["skipped"], [{"id": theirs, "reason": "not_found"}])

    def test_validation_and_auth(self) -> None:
        self.assertEqual(self.client.post("/api/v1/memory/items/bulk-decide", headers=self.a, json={"ids": [str(uuid4())], "decision": "superseded"}).status_code, 422)
        self.assertEqual(self.client.post("/api/v1/memory/items/bulk-decide", headers=self.a, json={"ids": [], "decision": "active"}).status_code, 422)
        self.assertEqual(self.client.post("/api/v1/memory/items/bulk-decide", headers=self.a, json={"ids": [str(uuid4()) for _ in range(101)], "decision": "active"}).status_code, 422)
        self.assertEqual(TestClient(app).post("/api/v1/memory/items/bulk-decide", json={"ids": [str(uuid4())], "decision": "active"}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
