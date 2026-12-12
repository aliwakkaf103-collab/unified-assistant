from __future__ import annotations

import os
import sys
import tempfile
import unittest
from uuid import uuid4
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

_PW = "Strong-Chat-Password-2026!"


class ApiCase(unittest.TestCase):
    SLUG = "b5"

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        auth_rate_limiter.reset()
        email = f"{cls.SLUG}@example.test"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": _PW, "display_name": "B5", "tenant_name": "B5 WS", "tenant_slug": f"{cls.SLUG}-ws"},
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": email, "password": _PW})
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

    def _page_all(self, base_url: str) -> list[str]:
        seen: list[str] = []
        cursor = None
        for _ in range(20):
            url = base_url + (f"&cursor={cursor}" if cursor else "")
            r = self.client.get(url, headers=self.headers)
            self.assertEqual(r.status_code, 200, r.text)
            data = r.json()["data"]
            seen += [i["id"] for i in data["items"]]
            cursor = data["next_cursor"]
            if not cursor:
                break
            cursor = cursor.replace("|", "%7C").replace("+", "%2B")
        self.assertEqual(len(seen), len(set(seen)), "paging returned a row twice")
        return seen


class TestProjectsAgentsCursorTies(ApiCase):
    SLUG = "pacursor"

    def test_projects_with_identical_created_at_are_all_paged(self) -> None:
        from app.db import db_session

        anchor = self.client.post("/api/v1/projects", json={"name": "Anchor", "key": f"AN{str(uuid4())[:6]}"}, headers=self.headers)
        self.assertEqual(anchor.status_code, 201, anchor.text)
        mine: list[str] = []
        with db_session() as conn:
            row = conn.execute("SELECT tenant_id, owner_id FROM projects WHERE id = ?", (anchor.json()["data"]["id"],)).fetchone()
            tenant_id, owner_id = str(row["tenant_id"]), str(row["owner_id"])
            for i in range(5):
                pid = str(uuid4())
                conn.execute(
                    "INSERT INTO projects (id, tenant_id, owner_id, key, name, status, created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, ?, 'active', '2026-06-01T00:00:00Z', '2026-06-01T00:00:00Z')",
                    (pid, tenant_id, owner_id, f"PK{i}{str(uuid4())[:4]}", f"tie-proj-{i}"),
                )
                mine.append(pid)
        for order in ("desc", "asc"):
            seen = self._page_all(f"/api/v1/projects?limit=2&sort_order={order}")
            for pid in mine:
                self.assertIn(pid, seen, f"sort_order={order} skipped a project sharing created_at")

    def test_agent_instances_with_identical_created_at_are_all_paged(self) -> None:
        from app.db import db_session

        proj = self.client.post("/api/v1/projects", json={"name": "Agents Cursor", "key": f"AC{str(uuid4())[:6]}"}, headers=self.headers)
        self.assertEqual(proj.status_code, 201, proj.text)
        project_id = proj.json()["data"]["id"]
        defn_r = self.client.post(
            "/api/v1/agents/definitions",
            json={"project_id": project_id, "key": f"ac{str(uuid4())[:6]}", "name": "Cursor Defn"},
            headers=self.headers,
        )
        self.assertEqual(defn_r.status_code, 201, defn_r.text)
        defn_id, defn_version = defn_r.json()["data"]["id"], defn_r.json()["data"]["version"]
        mine: list[str] = []
        with db_session() as conn:
            row = conn.execute("SELECT tenant_id FROM projects WHERE id = ?", (project_id,)).fetchone()
            tenant_id = str(row["tenant_id"])
            for _ in range(5):
                iid = str(uuid4())
                conn.execute(
                    "INSERT INTO agent_instances (id, tenant_id, project_id, definition_id, definition_version, state, operation_id, created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, ?, 'created', ?, '2026-06-01T00:00:00Z', '2026-06-01T00:00:00Z')",
                    (iid, tenant_id, project_id, defn_id, int(defn_version), str(uuid4())),
                )
                mine.append(iid)
        seen = self._page_all("/api/v1/agents/instances?limit=2")
        for iid in mine:
            self.assertIn(iid, seen, "paging skipped an agent instance sharing created_at")


if __name__ == "__main__":
    unittest.main()
