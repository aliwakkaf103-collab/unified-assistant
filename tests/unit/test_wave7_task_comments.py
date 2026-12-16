"""P06: task comments scoped to the caller's tenant.

Comments are created and deleted, never edited; only the author can delete.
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
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402


def _mk_user(client: TestClient, slug: str) -> dict:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"{slug}@example.test", "password": "Strong-W7-Password-2026!", "display_name": slug, "tenant_name": "W7 WS", "tenant_slug": slug},
    )
    assert reg.status_code == 201, reg.text
    login = client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-W7-Password-2026!"})
    assert login.status_code == 200, login.text
    return {"project_id": reg.json()["data"]["project_id"], "headers": {"Authorization": f"Bearer {login.json()['data']['access_token']}"}}


class TestTaskComments(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        a = _mk_user(cls.client, "w7-com-a")
        b = _mk_user(cls.client, "w7-com-b")
        cls.a_headers, cls.b_headers = a["headers"], b["headers"]
        task = cls.client.post("/api/v1/tasks", json={"project_id": a["project_id"], "title": "c", "task_type": "general", "input": {}}, headers=a["headers"])
        assert task.status_code in (200, 201, 202), task.text
        cls.task_id = task.json()["data"]["id"]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_create_list_delete_cycle(self) -> None:
        created = self.client.post(f"/api/v1/tasks/{self.task_id}/comments", json={"body": "first note"}, headers=self.a_headers)
        self.assertEqual(created.status_code, 201, created.text)
        comment_id = created.json()["data"]["id"]

        listing = self.client.get(f"/api/v1/tasks/{self.task_id}/comments", headers=self.a_headers)
        self.assertEqual(listing.status_code == 200, True, listing.text)
        items = listing.json()["data"]["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["body"], "first note")
        self.assertEqual(items[0]["author_name"], "w7-com-a")

        # Another tenant's user cannot even see the task (404), let alone delete.
        not_found = self.client.get(f"/api/v1/tasks/{self.task_id}/comments", headers=self.b_headers)
        self.assertEqual(not_found.status_code, 404, not_found.text)

        deleted = self.client.delete(f"/api/v1/tasks/{self.task_id}/comments/{comment_id}", headers=self.a_headers)
        self.assertEqual(deleted.status_code, 200, deleted.text)
        empty = self.client.get(f"/api/v1/tasks/{self.task_id}/comments", headers=self.a_headers)
        self.assertEqual(empty.json()["data"]["items"], [])

    def test_blank_body_rejected(self) -> None:
        res = self.client.post(f"/api/v1/tasks/{self.task_id}/comments", json={"body": "   "}, headers=self.a_headers)
        self.assertEqual(res.status_code, 400, res.text)

    def test_unauthenticated_rejected(self) -> None:
        res = TestClient(app).get(f"/api/v1/tasks/{self.task_id}/comments")
        self.assertEqual(res.status_code, 401, res.text)


if __name__ == "__main__":
    unittest.main()
