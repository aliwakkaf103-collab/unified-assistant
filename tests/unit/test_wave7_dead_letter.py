"""S33: read-only dead-letter endpoint lists tasks that exhausted retries.

Covers both states: entries present in the tenant's DLQ come back
newest-first with task id and reason; when the queue backend is unreachable
the endpoint says dlq_available=false instead of faking an empty list.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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


class FakeRedis:
    def __init__(self, entries: list[str]) -> None:
        self.entries = entries

    def lrange(self, key: str, start: int, stop: int) -> list[str]:
        return self.entries[start:] if stop == -1 else self.entries[start : stop + 1]


class TestDeadLetter(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "w7-dlq"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": f"{slug}@example.test", "password": "Strong-W7-Password-2026!", "display_name": "W7", "tenant_name": "W7 WS", "tenant_slug": slug},
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-W7-Password-2026!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_lists_entries_newest_first(self) -> None:
        entries = [
            json.dumps({"task_id": "older", "reason": "max_attempts_exceeded", "payload": {}, "ts": 1.0}),
            json.dumps({"task_id": "newer", "reason": "max_attempts_exceeded_after_lock_expiry", "payload": {}, "ts": 2.0}),
        ]
        with patch("worker.queue.RedisTaskQueue._get_client", return_value=FakeRedis(entries)):
            res = self.client.get("/api/v1/dead-letter/tasks", headers=self.headers)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertTrue(data["dlq_available"])
        self.assertEqual([i["task_id"] for i in data["items"]], ["newer", "older"])

    def test_unavailable_queue_reported_not_faked(self) -> None:
        with patch("worker.queue.RedisTaskQueue._get_client", return_value=None):
            res = self.client.get("/api/v1/dead-letter/tasks", headers=self.headers)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertFalse(data["dlq_available"])
        self.assertEqual(data["items"], [])

    def test_unauthenticated_rejected(self) -> None:
        res = TestClient(app).get("/api/v1/dead-letter/tasks")
        self.assertEqual(res.status_code, 401, res.text)


if __name__ == "__main__":
    unittest.main()
