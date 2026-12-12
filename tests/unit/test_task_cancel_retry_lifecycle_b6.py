"""Task cancel/retry state machine, tenant isolation and error envelopes. Cancel and retry had only 404/uuid-shape coverage."""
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


class TestTaskCancelRetry(ApiCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        r = cls.req(cls, "POST", "/api/v1/projects", json={"key": "tproj", "name": "T"})
        assert r.status_code == 201, r.text
        cls.project_id = r.json()["data"]["id"]

    def _task(self) -> str:
        r = self.req("POST", "/api/v1/tasks", json={"project_id": self.project_id, "title": "t"})
        self.assertEqual(r.status_code, 202, r.text)
        return r.json()["data"]["id"]

    def _tenant_id(self) -> str:
        return self.req("GET", "/api/v1/me").json()["data"]["active_tenant_id"]

    def _set(self, task_id: str, sql: str, params: tuple = ()) -> None:
        with db_session(tenant_id=self._tenant_id()) as conn:
            conn.execute(f"UPDATE tasks SET {sql} WHERE id = ?", (*params, task_id))

    def _status(self, task_id: str) -> str:
        return self.req("GET", f"/api/v1/tasks/{task_id}").json()["data"]["status"]

    def test_cancel_idle_task_then_conflict_on_second_cancel(self) -> None:
        tid = self._task()
        r = self.req("POST", f"/api/v1/tasks/{tid}/cancel", json={"reason": "changed mind"})
        self.assertEqual(r.status_code, 202, r.text)
        self.assertEqual(r.json()["data"]["status"], "cancelled")
        self.assertEqual(self._status(tid), "cancelled")
        again = self.req("POST", f"/api/v1/tasks/{tid}/cancel")
        self.assertEqual(again.status_code, 409, again.text)
        self.assertEqual(again.json()["error"]["code"], "CONFLICT")

    def test_cancel_running_locked_task_only_requests_cancel(self) -> None:
        tid = self._task()
        self._set(tid, "status = 'running', locked_by = 'worker-1'")
        r = self.req("POST", f"/api/v1/tasks/{tid}/cancel", json={"reason": "stop"})
        self.assertEqual(r.status_code, 202, r.text)
        self.assertEqual(r.json()["data"]["status"], "running")
        got = self.req("GET", f"/api/v1/tasks/{tid}").json()["data"]
        self.assertEqual(got["status"], "running")
        self.assertTrue(got["cancel_requested_at"])

    def test_retry_only_from_failed_expired_cancelled(self) -> None:
        tid = self._task()
        r = self.req("POST", f"/api/v1/tasks/{tid}/retry")
        self.assertEqual(r.status_code, 409, r.text)
        self.assertIn("pending", r.json()["error"]["message"])
        for status in ("failed", "expired", "cancelled"):
            self._set(tid, "status = ?, error_detail = '{}', locked_by = 'w', next_retry_at = '2030-01-01T00:00:00Z'", (status,))
            r = self.req("POST", f"/api/v1/tasks/{tid}/retry")
            self.assertEqual(r.status_code, 202, f"{status}: {r.text}")
            got = self.req("GET", f"/api/v1/tasks/{tid}").json()["data"]
            self.assertEqual(got["status"], "pending")
            self.assertIsNone(got["locked_by"])
            self.assertIsNone(got["next_retry_at"])
            self.assertIsNone(got["error_detail"])
        self._set(tid, "status = 'completed'")
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{tid}/retry").status_code, 409)

    def test_other_tenant_cannot_cancel_or_retry(self) -> None:
        tid = self._task()
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{tid}/cancel", hdrs=self.hdrs[1]).status_code, 404)
        self._set(tid, "status = 'failed'")
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{tid}/retry", hdrs=self.hdrs[1]).status_code, 404)
        self.assertEqual(self._status(tid), "failed")

    def test_unauthenticated_and_bad_ids(self) -> None:
        c = TestClient(app, raise_server_exceptions=False)
        tid = self._task()
        for action in ("cancel", "retry"):
            r = c.post(f"/api/v1/tasks/{tid}/{action}")
            self.assertEqual(r.status_code, 401, r.text)
            self.assertEqual(r.json()["error"]["code"], "UNAUTHENTICATED")
            r = self.req("POST", f"/api/v1/tasks/not-a-uuid/{action}")
            self.assertEqual(r.status_code, 400, r.text)
            self.assertIn("request_id", r.json()["meta"])

    def test_cancel_reason_is_persisted_in_error_detail(self) -> None:
        tid = self._task()
        self.req("POST", f"/api/v1/tasks/{tid}/cancel", json={"reason": "dup of other"})
        detail = self.req("GET", f"/api/v1/tasks/{tid}").json()["data"]["error_detail"]
        self.assertIn("dup of other", str(detail))


if __name__ == "__main__":
    unittest.main()
