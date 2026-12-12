"""Approval decision edge cases: reject, double decision, expiry, tampered task input, cancel race, validation, tenant isolation. Only the approve happy path was covered."""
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
import json  # noqa: E402
from uuid import uuid4  # noqa: E402

from app.helpers import hash_payload  # noqa: E402


class TestApprovalDecision(ApiCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        r = cls.req(cls, "POST", "/api/v1/projects", json={"key": "aproj", "name": "A"})
        assert r.status_code == 201, r.text
        cls.project_id = r.json()["data"]["id"]
        cls.tenant_id = cls.req(cls, "GET", "/api/v1/me").json()["data"]["active_tenant_id"]

    def _pending(self, *, expires_at: str = "2999-01-01T00:00:00Z", with_task: bool = True, hash_override: str | None = None) -> tuple[str, str | None]:
        task_id = None
        payload_hash = hash_payload({})
        if with_task:
            r = self.req("POST", "/api/v1/tasks", json={"project_id": self.project_id, "title": "needs approval"})
            self.assertEqual(r.status_code, 202, r.text)
            task_id = r.json()["data"]["id"]
        aid = str(uuid4())
        with db_session(tenant_id=self.tenant_id) as conn:
            if task_id:
                conn.execute("UPDATE tasks SET status = 'awaiting_approval' WHERE id = ?", (task_id,))
                row = conn.execute("SELECT input FROM tasks WHERE id = ?", (task_id,)).fetchone()
                payload_hash = hash_payload(json.loads(row["input"]) if isinstance(row["input"], str) else row["input"])
            conn.execute(
                "INSERT INTO approval_requests (id, tenant_id, project_id, task_id, action_type, risk_level, payload, payload_hash, reason, status, expires_at, created_at) "
                "VALUES (?, ?, ?, ?, 'shell', 'high', '{}', ?, 'r', 'pending', ?, '2026-01-01T00:00:00Z')",
                (aid, self.tenant_id, self.project_id, task_id, hash_override or payload_hash, expires_at),
            )
        return aid, task_id

    def _decide(self, aid: str, decision: str = "approved", reason: str = "ok", hdrs=None):
        return self.req("POST", f"/api/v1/approvals/{aid}/decision", hdrs=hdrs, json={"decision": decision, "reason": reason})

    def _task(self, tid: str) -> dict:
        return self.req("GET", f"/api/v1/tasks/{tid}").json()["data"]

    def _approval(self, aid: str) -> dict:
        items = self.req("GET", "/api/v1/approvals?limit=100").json()["data"]["items"]
        return next(i for i in items if i["id"] == aid)

    def test_reject_fails_the_task_and_records_decider(self) -> None:
        aid, tid = self._pending()
        r = self._decide(aid, "rejected", "too risky")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["data"]["status"], "rejected")
        self.assertEqual(self._task(tid)["status"], "failed")
        a = self._approval(aid)
        self.assertEqual((a["status"], a["decision_reason"]), ("rejected", "too risky"))
        self.assertTrue(a["decided_by"] and a["decided_at"])

    def test_approve_moves_task_to_running_and_second_decision_conflicts(self) -> None:
        aid, tid = self._pending()
        self.assertEqual(self._decide(aid).status_code, 200)
        self.assertEqual(self._task(tid)["status"], "running")
        again = self._decide(aid, "rejected", "changed")
        self.assertEqual(again.status_code, 409, again.text)
        self.assertIn("already approved", again.json()["error"]["message"])
        self.assertEqual(self._task(tid)["status"], "running")

    def test_expired_request_is_marked_expired_and_expires_the_task(self) -> None:
        aid, tid = self._pending(expires_at="2000-01-01T00:00:00Z")
        r = self._decide(aid)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertIn("expired", r.json()["error"]["message"])
        self.assertEqual(self._approval(aid)["status"], "expired")
        self.assertEqual(self._task(tid)["status"], "expired")

    def test_changed_task_input_invalidates_approval_and_fails_task(self) -> None:
        aid, tid = self._pending(hash_override="0" * 64)
        r = self._decide(aid)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertIn("new approval is required", r.json()["error"]["message"])
        a = self._approval(aid)
        self.assertEqual(a["status"], "expired")
        self.assertIn("input changed", a["decision_reason"])
        self.assertEqual(self._task(tid)["status"], "failed")

    def test_task_cancel_requested_blocks_approval(self) -> None:
        aid, tid = self._pending()
        with db_session(tenant_id=self.tenant_id) as conn:
            conn.execute("UPDATE tasks SET cancel_requested_at = '2026-01-02T00:00:00Z' WHERE id = ?", (tid,))
        r = self._decide(aid)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(self._approval(aid)["status"], "expired")
        self.assertNotEqual(self._task(tid)["status"], "running")

    def test_task_not_awaiting_approval_blocks_decision(self) -> None:
        aid, tid = self._pending()
        with db_session(tenant_id=self.tenant_id) as conn:
            conn.execute("UPDATE tasks SET status = 'cancelled' WHERE id = ?", (tid,))
        self.assertEqual(self._decide(aid).status_code, 409)
        self.assertEqual(self._task(tid)["status"], "cancelled")

    def test_approval_without_task_can_be_decided(self) -> None:
        aid, tid = self._pending(with_task=False)
        self.assertIsNone(tid)
        r = self._decide(aid, "approved", "fine")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["data"]["audit_event_id"])

    def test_validation_and_unknown_and_foreign_tenant(self) -> None:
        aid, _ = self._pending()
        for body in ({"decision": "maybe", "reason": "x"}, {"decision": "approved", "reason": ""}, {"decision": "approved"}, {}):
            r = self.req("POST", f"/api/v1/approvals/{aid}/decision", json=body)
            self.assertEqual(r.status_code, 422, f"{body}: {r.text}")
        self.assertEqual(self._decide(str(uuid4())).status_code, 404)
        self.assertEqual(self._decide("nope").status_code, 400)
        self.assertEqual(self._decide(aid, hdrs=self.hdrs[1]).status_code, 404)
        self.assertEqual(self._approval(aid)["status"], "pending")
        self.assertEqual(TestClient(app, raise_server_exceptions=False).post(f"/api/v1/approvals/{aid}/decision", json={"decision": "approved", "reason": "x"}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
