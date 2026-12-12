"""S31: Idempotency-Key support on task create.

Verifies the existing implementation on main: a replayed POST /api/v1/tasks
with the same Idempotency-Key and identical payload returns the recorded
response without creating a second task; the same key with a different
payload is a 409; without a key each call creates a new task.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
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


class TestTaskCreateIdempotency(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "w7-idem"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": f"{slug}@example.test", "password": "Strong-W7-Password-2026!", "display_name": "W7", "tenant_name": "W7 WS", "tenant_slug": slug},
        )
        assert reg.status_code == 201, reg.text
        cls.project_id = reg.json()["data"]["project_id"]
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

    def _create(self, key: str | None, title: str):
        hdrs = dict(self.headers)
        if key:
            hdrs["Idempotency-Key"] = key
        return self.client.post("/api/v1/tasks", json={"project_id": self.project_id, "title": title, "task_type": "general", "input": {}}, headers=hdrs)

    def test_same_key_same_payload_replays_recorded_response(self) -> None:
        key = f"w7-{uuid4().hex}"
        first = self._create(key, "idem task one")
        self.assertEqual(first.status_code, 202, first.text)
        second = self._create(key, "idem task one")
        self.assertEqual(second.status_code, 202, second.text)
        self.assertEqual(first.json()["data"]["id"], second.json()["data"]["id"])
        # Only one task exists for this title.
        listing = self.client.get(f"/api/v1/tasks?project_id={self.project_id}&limit=100", headers=self.headers)
        titles = [t["id"] for t in listing.json()["data"]["items"] if t["title"] == "idem task one"]
        self.assertEqual(len(titles), 1)

    def test_same_key_different_payload_conflicts(self) -> None:
        key = f"w7-{uuid4().hex}"
        first = self._create(key, "idem task A")
        self.assertEqual(first.status_code, 202, first.text)
        conflict = self._create(key, "idem task B different")
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(conflict.json()["error"]["code"], "CONFLICT")

    def test_no_key_creates_distinct_tasks(self) -> None:
        a = self._create(None, "no-key task")
        b = self._create(None, "no-key task")
        self.assertEqual(a.status_code, 202, a.text)
        self.assertEqual(b.status_code, 202, b.text)
        self.assertNotEqual(a.json()["data"]["id"], b.json()["data"]["id"])


if __name__ == "__main__":
    unittest.main()
