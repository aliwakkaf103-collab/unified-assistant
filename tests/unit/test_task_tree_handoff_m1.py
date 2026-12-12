"""Ops 8/9: child-task cap, parent budget guard, tree rollup, bounded handoff with audit."""
from __future__ import annotations

import json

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
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-B6-Password-2026!"


def _register(client: TestClient, slug: str) -> dict[str, str]:
    email = f"{slug}@example.test"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"},
    )
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


class ApiCase(unittest.TestCase):
    SLUGS: tuple[str, ...] = ("alpha", "beta")

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.hdrs = [_register(cls.client, s) for s in cls.SLUGS]
        cls.a = cls.hdrs[0]

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def req(self, method: str, path: str, hdrs=None, **kw):
        # cookie-less client so the bearer header alone decides identity
        c = TestClient(app, raise_server_exceptions=False)
        return c.request(method, path, headers=hdrs if hdrs is not None else self.a, **kw)



class TestTaskTree(ApiCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        r = cls.req(cls, "POST", "/api/v1/projects", json={"key": "tree", "name": "T"})
        assert r.status_code == 201, r.text
        cls.project_id = r.json()["data"]["id"]

    def _task(self, budget: float = 1.0, hdrs=None) -> str:
        r = self.req("POST", "/api/v1/tasks", hdrs=hdrs, json={"project_id": self.project_id, "title": "plan", "budget_max_usd": budget})
        self.assertEqual(r.status_code, 202, r.text)
        return r.json()["data"]["id"]

    def _tenant_id(self) -> str:
        return self.req("GET", "/api/v1/me").json()["data"]["active_tenant_id"]

    def _complete(self, tid: str, result: str) -> None:
        with db_session(tenant_id=self._tenant_id()) as conn:
            stored = json.dumps(result) if conn.dialect == "postgresql" else result
            conn.execute("UPDATE tasks SET status = 'completed', result = ? WHERE id = ?", (stored, tid))

    def _child(self, pid: str, budget: float = 0.1, hdrs=None):
        return self.req("POST", f"/api/v1/tasks/{pid}/children", hdrs=hdrs, json={"title": "kid", "budget_max_usd": budget})

    def test_child_cap_enforced(self) -> None:
        pid = self._task(budget=100)
        for _ in range(8):
            self.assertEqual(self._child(pid).status_code, 202)
        r = self._child(pid)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(r.json()["error"]["code"], "CHILD_CAP_REACHED")
        tree = self.req("GET", f"/api/v1/tasks/{pid}/tree").json()["data"]
        self.assertEqual(tree["rollup"]["child_count"], 8)
        self.assertEqual(tree["rollup"]["slots_left"], 0)
        self.assertEqual(len(tree["children"]), 8)

    def test_cancelled_child_frees_a_slot_and_budget(self) -> None:
        pid = self._task(budget=0.2)
        a = self._child(pid, 0.2).json()["data"]["id"]
        self.assertEqual(self._child(pid, 0.1).status_code, 409)
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{a}/cancel").status_code, 202)
        self.assertEqual(self._child(pid, 0.2).status_code, 202)

    def test_parent_budget_guard(self) -> None:
        pid = self._task(budget=0.25)
        self.assertEqual(self._child(pid, 0.2).status_code, 202)
        r = self._child(pid, 0.1)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(r.json()["error"]["code"], "PLAN_BUDGET_EXCEEDED")
        t = self.req("GET", f"/api/v1/tasks/{pid}/tree").json()["data"]["rollup"]
        self.assertAlmostEqual(t["allocated_usd"], 0.2)
        self.assertAlmostEqual(t["unallocated_usd"], 0.05)

    def test_no_grandchildren_and_tenant_isolation(self) -> None:
        pid = self._task(budget=5)
        cid = self._child(pid).json()["data"]["id"]
        r = self._child(cid)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(self.req("GET", f"/api/v1/tasks/{pid}/tree", hdrs=self.hdrs[1]).status_code, 404)
        self.assertEqual(self._child(pid, hdrs=self.hdrs[1]).status_code, 404)
        self.assertEqual(self.req("GET", "/api/v1/tasks/not-a-uuid/tree").status_code, 400)
        # tree of a child resolves to its parent
        self.assertEqual(self.req("GET", f"/api/v1/tasks/{cid}/tree").json()["data"]["parent"]["id"], pid)

    def test_denial_is_audited(self) -> None:
        pid = self._task(budget=0.05)
        self.assertEqual(self._child(pid, 0.5).status_code, 409)
        with db_session(tenant_id=self._tenant_id()) as conn:
            n = conn.execute("SELECT COUNT(*) AS c FROM audit_events WHERE action = 'task.child_rejected'").fetchone()["c"]
        self.assertGreaterEqual(n, 1)

    def test_handoff_bounded_and_audited(self) -> None:
        pid = self._task(budget=5)
        a = self._child(pid).json()["data"]["id"]
        b = self._child(pid).json()["data"]["id"]
        self._complete(a, "x" * 9000)
        r = self.req("POST", f"/api/v1/tasks/{b}/handoff", json={"from_task_id": a})
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertTrue(d["truncated"])
        self.assertEqual(d["chars"], 4000)
        self.assertEqual(d["original_chars"], 9000)
        import json as _j
        inp = _j.loads(self.req("GET", f"/api/v1/tasks/{b}").json()["data"]["input"])
        self.assertEqual(len(inp["handoff"][0]["text"]), 4000)
        self.assertTrue(inp["handoff"][0]["untrusted"])
        with db_session(tenant_id=self._tenant_id()) as conn:
            n = conn.execute("SELECT COUNT(*) AS c FROM audit_events WHERE action = 'task.handoff'").fetchone()["c"]
        self.assertGreaterEqual(n, 1)
        again = self.req("POST", f"/api/v1/tasks/{b}/handoff", json={"from_task_id": a})
        self.assertEqual(again.status_code, 409)

    def test_handoff_rejections(self) -> None:
        pid = self._task(budget=5)
        a = self._child(pid).json()["data"]["id"]
        b = self._child(pid).json()["data"]["id"]
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{b}/handoff", json={"from_task_id": a}).status_code, 409)  # source not completed
        self._complete(a, "ok")
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{a}/handoff", json={"from_task_id": a}).status_code, 422)  # self
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{a}/handoff", json={"from_task_id": b}).status_code, 409)  # target completed
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{b}/handoff", hdrs=self.hdrs[1], json={"from_task_id": a}).status_code, 404)
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{b}/handoff", json={"from_task_id": a, "max_chars": 4001}).status_code, 422)
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{b}/handoff", json={"from_task_id": a, "max_chars": 1}).status_code, 200)


if __name__ == "__main__":
    unittest.main()
