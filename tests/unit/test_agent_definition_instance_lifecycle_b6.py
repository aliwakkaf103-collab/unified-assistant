"""Agent definition approval (version/If-Match conflicts), launch gating (approved only, autonomy cap, idempotency) and the stop state machine. Only one happy path existed."""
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
from uuid import uuid4  # noqa: E402


class TestAgentLifecycle(ApiCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        r = cls.req(cls, "POST", "/api/v1/projects", json={"key": "agproj", "name": "Ag"})
        assert r.status_code == 201, r.text
        cls.project_id = r.json()["data"]["id"]
        cls.tenant_id = cls.req(cls, "GET", "/api/v1/me").json()["data"]["active_tenant_id"]

    def _definition(self, max_autonomy: int = 2) -> str:
        r = self.req("POST", "/api/v1/agents/definitions", json={"project_id": self.project_id, "key": f"k-{uuid4().hex[:6]}", "name": "A", "max_autonomy_level": max_autonomy})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def _approved(self, **kw) -> str:
        d = self._definition(**kw)
        r = self.req("POST", f"/api/v1/agents/definitions/{d}/approve", json={"version": 1, "review_note": "ok"})
        self.assertEqual(r.status_code, 200, r.text)
        return d

    def _instance(self, state: str) -> str:
        d = self._approved()
        r = self.req("POST", "/api/v1/agents/instances", json={"definition_id": d})
        self.assertEqual(r.status_code, 202, r.text)
        iid = r.json()["data"]["id"]
        with db_session(tenant_id=self.tenant_id) as conn:
            conn.execute("UPDATE agent_instances SET state = ? WHERE id = ?", (state, iid))
        return iid

    def test_launch_requires_approved_definition(self) -> None:
        d = self._definition()
        r = self.req("POST", "/api/v1/agents/instances", json={"definition_id": d})
        self.assertEqual(r.status_code, 409, r.text)
        self.assertIn("approved", r.json()["error"]["message"])
        self.assertEqual(self.req("POST", "/api/v1/agents/instances", json={"definition_id": str(uuid4())}).status_code, 404)

    def test_approve_version_conflicts(self) -> None:
        d = self._definition()
        self.assertEqual(self.req("POST", f"/api/v1/agents/definitions/{d}/approve", json={"version": 7}).status_code, 409)
        r = self.req("POST", f"/api/v1/agents/definitions/{d}/approve", json={"version": 1}, hdrs={**self.a, "If-Match": '"9"'})
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(self.req("POST", f"/api/v1/agents/definitions/{d}/approve", json={"version": 0}).status_code, 422)
        r = self.req("POST", f"/api/v1/agents/definitions/{d}/approve", json={"version": 1}, hdrs={**self.a, "If-Match": '"1"'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["data"]["status"], "approved")

    def test_autonomy_cannot_exceed_definition_cap(self) -> None:
        d = self._approved(max_autonomy=2)
        r = self.req("POST", "/api/v1/agents/instances", json={"definition_id": d, "autonomy_level": 3})
        self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual(r.json()["error"]["code"], "POLICY_DENIED")
        self.assertEqual(self.req("POST", "/api/v1/agents/instances", json={"definition_id": d, "autonomy_level": 2}).status_code, 202)
        self.assertEqual(self.req("POST", "/api/v1/agents/instances", json={"definition_id": d, "autonomy_level": 6}).status_code, 422)

    def test_idempotency_key_replays_or_conflicts(self) -> None:
        d = self._approved()
        h = {**self.a, "Idempotency-Key": f"k-{uuid4().hex}"}
        first = self.req("POST", "/api/v1/agents/instances", hdrs=h, json={"definition_id": d})
        again = self.req("POST", "/api/v1/agents/instances", hdrs=h, json={"definition_id": d})
        self.assertEqual((first.status_code, again.status_code), (202, 202))
        self.assertEqual(first.json()["data"]["id"], again.json()["data"]["id"])
        diff = self.req("POST", "/api/v1/agents/instances", hdrs=h, json={"definition_id": d, "autonomy_level": 1})
        self.assertEqual(diff.status_code, 409, diff.text)

    def test_stop_state_machine(self) -> None:
        expected = {"running": "stopping", "waiting": "stopping", "degraded": "stopping", "queued": "stopped", "failed": "stopped", "quarantined": "stopped", "stopped": "stopped", "created": "stopped", "stopping": "stopped"}
        for state, target in expected.items():
            iid = self._instance(state)
            r = self.req("POST", f"/api/v1/agents/instances/{iid}/stop", json={})
            self.assertEqual(r.status_code, 202, f"{state}: {r.text}")
            self.assertEqual(r.json()["data"]["state"], target, state)
        for state in ("starting",):
            iid = self._instance(state)
            r = self.req("POST", f"/api/v1/agents/instances/{iid}/stop", json={})
            self.assertEqual(r.status_code, 409, f"{state}: {r.text}")

    def test_stop_unknown_foreign_and_unauthenticated(self) -> None:
        iid = self._instance("running")
        self.assertEqual(self.req("POST", f"/api/v1/agents/instances/{uuid4()}/stop", json={}).status_code, 404)
        self.assertEqual(self.req("POST", "/api/v1/agents/instances/x/stop", json={}).status_code, 400)
        self.assertEqual(self.req("POST", f"/api/v1/agents/instances/{iid}/stop", hdrs=self.hdrs[1], json={}).status_code, 404)
        self.assertEqual(TestClient(app, raise_server_exceptions=False).post(f"/api/v1/agents/instances/{iid}/stop", json={}).status_code, 401)

    def test_foreign_tenant_cannot_approve_or_launch(self) -> None:
        d = self._definition()
        self.assertEqual(self.req("POST", f"/api/v1/agents/definitions/{d}/approve", hdrs=self.hdrs[1], json={"version": 1}).status_code, 404)
        self.assertEqual(self.req("POST", "/api/v1/agents/instances", hdrs=self.hdrs[1], json={"definition_id": d}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
