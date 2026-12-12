"""Tainted propagation: untrusted-source content never auto-approves above read-only."""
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



from policies import authorize_action  # noqa: E402
from policies.taint import apply_taint, is_tainted  # noqa: E402
from domain import AutonomyLevel, RiskLevel  # noqa: E402


def _decide(risk, autonomy, tainted, approved=False):
    return authorize_action(
        scope="p", allowed_actions={"general"}, action_type="general", risk_level=risk, autonomy_level=autonomy,
        remaining_budget=5.0, estimated_cost=0.01, approval_valid=approved, tainted=tainted,
    )


class TestTaintPolicy(unittest.TestCase):
    def test_tainted_above_read_only_always_waits_even_at_top_autonomy(self) -> None:
        for risk in (RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL):
            d = _decide(risk, AutonomyLevel.L5_BOUNDED_AUTO, True)
            self.assertEqual(d.decision, "WAIT_FOR_APPROVAL", risk)
        self.assertEqual(_decide(RiskLevel.MEDIUM, AutonomyLevel.L5_BOUNDED_AUTO, True).reason, "tainted_requires_approval")

    def test_untainted_behaviour_unchanged(self) -> None:
        self.assertEqual(_decide(RiskLevel.MEDIUM, AutonomyLevel.L5_BOUNDED_AUTO, False).decision, "ALLOW")
        self.assertEqual(_decide(RiskLevel.MEDIUM, AutonomyLevel.L2_INTERNAL, False).reason, "approval_required")

    def test_read_only_still_runs_and_human_approval_is_honoured(self) -> None:
        self.assertEqual(_decide(RiskLevel.LOW, AutonomyLevel.L4_DELEGATED, True).decision, "ALLOW")
        self.assertEqual(_decide(RiskLevel.MEDIUM, AutonomyLevel.L5_BOUNDED_AUTO, True, approved=True).decision, "ALLOW")

    def test_taint_helpers(self) -> None:
        self.assertTrue(is_tainted({"tainted": True}))
        for src in ("email", "WEB", " message "):
            self.assertTrue(is_tainted({"source": src}))
        self.assertFalse(is_tainted({"source": "user", "tainted": False}))
        self.assertFalse(is_tainted(None))
        self.assertTrue(apply_taint({"x": 1}, {"source": "email"})["tainted"])
        self.assertNotIn("tainted", apply_taint({"x": 1}, {"y": 2}))
        # A child cannot clear taint by saying tainted false when the parent is tainted.
        self.assertTrue(apply_taint({"tainted": False}, {"tainted": True})["tainted"])


class TestTaintPropagationApi(ApiCase):
    SLUGS = ("taint",)

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        r = cls.req(cls, "POST", "/api/v1/projects", json={"key": "taint", "name": "T"})
        assert r.status_code == 201, r.text
        cls.project_id = r.json()["data"]["id"]

    def _task(self, **extra) -> str:
        body = {"project_id": self.project_id, "title": "t", "budget_max_usd": 1.0, **extra}
        r = self.req("POST", "/api/v1/tasks", json=body)
        self.assertEqual(r.status_code, 202, r.text)
        return r.json()["data"]["id"]

    def _input(self, tid: str) -> dict:
        tenant = self.req("GET", "/api/v1/me").json()["data"]["active_tenant_id"]
        with db_session(tenant_id=tenant) as conn:
            raw = conn.execute("SELECT input FROM tasks WHERE id = ?", (tid,)).fetchone()["input"]
        return raw if isinstance(raw, dict) else json.loads(raw)

    def test_untrusted_source_marks_task_tainted(self) -> None:
        self.assertTrue(self._input(self._task(input={"source": "email"}))["tainted"])
        self.assertNotIn("tainted", self._input(self._task(input={"note": "x"})))

    def test_dependency_and_child_inherit_taint(self) -> None:
        parent = self._task(input={"source": "web"})
        dep = self._task(dependencies=[parent])
        self.assertTrue(self._input(dep)["tainted"])
        kid = self.req("POST", f"/api/v1/tasks/{parent}/children", json={"title": "kid", "budget_max_usd": 0.1, "input": {"tainted": False}})
        self.assertEqual(kid.status_code, 202, kid.text)
        self.assertTrue(self._input(kid.json()["data"]["id"])["tainted"])
        clean_parent = self._task()
        clean_kid = self.req("POST", f"/api/v1/tasks/{clean_parent}/children", json={"title": "kid", "budget_max_usd": 0.1})
        self.assertNotIn("tainted", self._input(clean_kid.json()["data"]["id"]))


if __name__ == "__main__":
    unittest.main()
