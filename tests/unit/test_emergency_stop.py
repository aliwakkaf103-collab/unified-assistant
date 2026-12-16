"""Owner emergency stop: activation sweeps tasks and queued device commands,
approval decisions are blocked with 423 while stopped, resume needs the exact
confirmation phrase, and only the tenant owner holds automation:control."""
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
from uuid import uuid4  # noqa: E402
from app.helpers import utc_now  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-ES-Password-2026!"


class TestEmergencyStop(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": "es-owner@example.test", "password": _PW, "display_name": "es", "tenant_name": "es WS", "tenant_slug": "es-ws"},
        )
        assert reg.status_code == 201, reg.text
        login = TestClient(app, raise_server_exceptions=False).post(
            "/api/v1/auth/session", json={"email": "es-owner@example.test", "password": _PW})
        assert login.status_code == 200, login.text
        cls.hdrs = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        me = cls.client.get("/api/v1/me", headers=cls.hdrs).json()["data"]
        cls.tenant_id = me["active_tenant_id"]
        cls.user_id = me["user"]["id"] if "user" in me else me.get("id") or me.get("user_id")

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

    def req(self, method: str, path: str, **kw):
        c = TestClient(app, raise_server_exceptions=False)
        return c.request(method, path, headers=self.hdrs, **kw)

    def _seed(self) -> None:
        r = self.req("POST", "/api/v1/projects", json={"key": "esproj", "name": "ES"})
        assert r.status_code == 201, r.text
        self.project_id = r.json()["data"]["id"]
        project_id = self.project_id
        with db_session(tenant_id=self.tenant_id) as conn:
            now = utc_now()
            for tid, status in (("es-run", "running"), ("es-pend", "pending"), ("es-done", "completed")):
                conn.execute(
                    "INSERT INTO tasks (id, tenant_id, project_id, created_by, title, status, operation_id, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, 't', ?, ?, ?, ?)",
                    (tid, self.tenant_id, project_id, self.user_id, status, tid, now, now),
                )
            conn.execute(
                "INSERT INTO devices (id, tenant_id, user_id, platform, device_name, created_at, updated_at) VALUES ('es-dev', ?, ?, 'android', 'phone', ?, ?)",
                (self.tenant_id, self.user_id, now, now),
            )
            conn.execute(
                "INSERT INTO device_commands (id, tenant_id, device_id, kind, payload, status, created_by, created_at) "
                "VALUES ('es-cmd', ?, 'es-dev', 'torch', '{}', 'queued', ?, ?)",
                (self.tenant_id, self.user_id, now),
            )

    def _row(self, table: str, rid: str) -> dict:
        with db_session(tenant_id=self.tenant_id) as conn:
            return dict(conn.execute(f"SELECT * FROM {table} WHERE id = ?", (rid,)).fetchone())

    def test_full_stop_block_resume_cycle(self) -> None:
        self._seed()
        r = self.req("POST", "/api/v1/control/emergency-stop", json={"reason": "drill"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()["data"]
        self.assertTrue(data["emergency_stopped"])
        self.assertEqual(data["tasks_requested_to_cancel"], 1)
        self.assertEqual(data["pending_tasks_cancelled"], 1)
        self.assertEqual(data["queued_device_commands_cancelled"], 1)
        self.assertFalse(data["can_force_interrupt_provider_or_device_work"])

        run = self._row("tasks", "es-run")
        self.assertEqual(run["status"], "running")  # asked to stop, not killed
        self.assertTrue(run["cancel_requested_at"])
        self.assertEqual(self._row("tasks", "es-pend")["status"], "cancelled")
        self.assertEqual(self._row("tasks", "es-done")["status"], "completed")  # untouched
        self.assertEqual(self._row("device_commands", "es-cmd")["status"], "cancelled")

        state = self.req("GET", "/api/v1/control/automation").json()["data"]
        self.assertTrue(state["emergency_stopped"])
        self.assertEqual(state["reason"], "drill")

        # approvals blocked while stopped
        aid = str(uuid4())
        with db_session(tenant_id=self.tenant_id) as conn:
            conn.execute(
                "INSERT INTO approval_requests (id, tenant_id, project_id, action_type, risk_level, payload_hash, status, expires_at, created_at) "
                "VALUES (?, ?, ?, 'shell', 'high', 'h', 'pending', '2999-01-01T00:00:00Z', ?)",
                (aid, self.tenant_id, self.project_id, utc_now()),
            )
        blocked = self.req("POST", f"/api/v1/approvals/{aid}/decision", json={"decision": "approved", "reason": "ok"})
        self.assertEqual(blocked.status_code, 423, blocked.text)
        self.assertEqual(blocked.json()["error"]["code"], "EMERGENCY_STOP_ACTIVE")
        # rejections still allowed
        rejected = self.req("POST", f"/api/v1/approvals/{aid}/decision", json={"decision": "rejected", "reason": "no"})
        self.assertEqual(rejected.status_code, 200, rejected.text)

        # resume needs the exact phrase
        wrong = self.req("POST", "/api/v1/control/emergency-resume", json={"confirmation": "resume"})
        self.assertEqual(wrong.status_code, 422, wrong.text)
        ok = self.req("POST", "/api/v1/control/emergency-resume", json={"confirmation": "RESUME A30"})
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertFalse(self.req("GET", "/api/v1/control/automation").json()["data"]["emergency_stopped"])

        # second resume conflicts
        again = self.req("POST", "/api/v1/control/emergency-resume", json={"confirmation": "RESUME A30"})
        self.assertEqual(again.status_code, 409, again.text)

    def test_permission_owner_and_admin_only(self) -> None:
        from policies import Role, has_permission
        self.assertTrue(has_permission(Role.OWNER, "automation:control"))
        self.assertTrue(has_permission(Role.ADMIN, "automation:control"))
        for role in (Role.OPERATOR, Role.DEVELOPER, Role.REVIEWER, Role.MEMBER):
            self.assertFalse(has_permission(role, "automation:control"), role)


if __name__ == "__main__":
    unittest.main()
