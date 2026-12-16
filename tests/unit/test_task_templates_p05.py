"""P05: task templates (create/list/delete, unique name, max 50, tenant isolation, migration shape)."""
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
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-P05-Password-2026!"


def _register(client: TestClient, slug: str) -> dict[str, str]:
    email = f"{slug}@example.test"
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"})
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


class TestTaskTemplates(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.a = _register(cls.client, "p05a")
        cls.b = _register(cls.client, "p05b")

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _mk(self, headers, name, **kw):
        return self.client.post("/api/v1/task-templates", json={"name": name, "title": f"Title {name}", **kw}, headers=headers)

    def test_create_list_delete_and_isolation(self) -> None:
        r = self._mk(self.a, "weekly report", task_type="research", priority=2, input={"topic": "sales", "ar": "تقرير"})
        self.assertEqual(r.status_code, 201, r.text)
        d = r.json()["data"]
        self.assertEqual((d["task_type"], d["priority"], d["input"]["topic"]), ("research", 2, "sales"))
        tid = d["id"]
        listed = self.client.get("/api/v1/task-templates", headers=self.a).json()["data"]
        self.assertIn(tid, [i["id"] for i in listed["items"]])
        self.assertEqual(listed["max"], 50)
        # duplicate name -> 409, other tenant may reuse the name
        self.assertEqual(self._mk(self.a, "weekly report").status_code, 409)
        self.assertEqual(self._mk(self.b, "weekly report").status_code, 201)
        # other tenant cannot see or delete it
        self.assertNotIn(tid, [i["id"] for i in self.client.get("/api/v1/task-templates", headers=self.b).json()["data"]["items"]])
        self.assertEqual(self.client.delete(f"/api/v1/task-templates/{tid}", headers=self.b).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/v1/task-templates/{tid}", headers=self.a).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/v1/task-templates/{tid}", headers=self.a).status_code, 404)

    def test_validation_and_auth(self) -> None:
        self.assertEqual(self.client.delete("/api/v1/task-templates/nope", headers=self.a).status_code, 400)
        self.assertEqual(self._mk(self.a, "   ").status_code, 422)
        self.assertEqual(self._mk(self.a, "badprio", priority=9).status_code, 422)
        self.assertEqual(self._mk(self.a, "x" * 101).status_code, 422)
        self.assertEqual(self._mk(self.a, "huge", input={"k": "v" * 70000}).status_code, 422)
        self.assertIn(self.client.get("/api/v1/task-templates").status_code, (401, 403))

    def test_limit_of_50_per_tenant(self) -> None:
        c = _register(self.client, "p05c")
        for i in range(50):
            self.assertEqual(self._mk(c, f"t{i}").status_code, 201)
        over = self._mk(c, "one-too-many")
        self.assertEqual(over.status_code, 409, over.text)
        self.assertEqual(len(self.client.get("/api/v1/task-templates", headers=c).json()["data"]["items"]), 50)

    def test_migration_shape(self) -> None:
        t = (ROOT_DIR / "migrations/versions/0031_task_templates.py").read_text()
        self.assertIn('down_revision = "0030_plan_gate"', t)
        self.assertIn("id UUID PRIMARY KEY", t)
        self.assertIn("ENABLE ROW LEVEL SECURITY", t)
        self.assertIn("FORCE ROW LEVEL SECURITY", t)
        self.assertIn("GRANT SELECT, INSERT, DELETE ON task_templates TO ai_app_user", t)
        self.assertIn("UNIQUE (tenant_id, name)", t)


if __name__ == "__main__":
    unittest.main()
