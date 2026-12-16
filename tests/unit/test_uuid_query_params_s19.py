"""S19: query-string ids are validated as UUIDs before any query runs (PG 500 -> 400).

Companion to test_uuid_path_params.py. List/search endpoints took project_id,
document_id or asset_id as free text and bound it against UUID columns, so a
malformed value raised on PostgreSQL and surfaced as a 500 (SQLite hid it).
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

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

BAD = "not-a-uuid"


class TestUuidQueryParams(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "uuid-query"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Strong-Uuid-Password-2026!",
                "display_name": "Uuid",
                "tenant_name": "Uuid WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-Uuid-Password-2026!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _expect_400(self, resp) -> None:
        self.assertEqual(resp.status_code, 400, f"{resp.request.method} {resp.request.url.path}: {resp.text}")
        self.assertEqual(resp.json()["error"]["code"], "VALIDATION_ERROR")

    def test_malformed_query_ids_rejected(self) -> None:
        for url in (
            f"/api/v1/agents/definitions?project_id={BAD}",
            f"/api/v1/agents/instances?project_id={BAD}",
            f"/api/v1/tasks?project_id={BAD}",
            f"/api/v1/conversations?project_id={BAD}",
            f"/api/v1/conversations/search?q=x&project_id={BAD}",
            f"/api/v1/knowledge/search?query=x&project_id={BAD}",
            f"/api/v1/knowledge/search?query=x&document_id={BAD}",
            f"/api/v1/soc/events?asset_id={BAD}",
        ):
            self._expect_400(self.client.get(url, headers=self.headers))

    def test_valid_and_absent_query_ids_still_work(self) -> None:
        good = "00000000-0000-4000-8000-000000000001"
        for url in (
            "/api/v1/agents/definitions",
            f"/api/v1/agents/definitions?project_id={good}",
            f"/api/v1/agents/instances?project_id={good}",
            f"/api/v1/tasks?project_id={good}",
            "/api/v1/conversations",
            f"/api/v1/conversations?project_id={good}",
            f"/api/v1/knowledge/search?query=x&document_id={good}",
            f"/api/v1/soc/events?asset_id={good}",
        ):
            r = self.client.get(url, headers=self.headers)
            self.assertEqual(r.status_code, 200, f"{url}: {r.text}")


if __name__ == "__main__":
    unittest.main()
