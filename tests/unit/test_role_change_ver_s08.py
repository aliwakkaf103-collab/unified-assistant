"""S08: a membership role change bumps token_version, so old access tokens die at once and a refresh carries the new role."""
from __future__ import annotations

import os
import unittest

from _sessions_common import login, make_db, register

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from app.roles import set_membership_role  # noqa: E402


class TestRoleChange(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.email = register(cls.client, "s08a")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def _ids(self):
        with db_session() as conn:
            u = conn.execute("SELECT id FROM users WHERE email = ?", (self.email,)).fetchone()
            t = conn.execute("SELECT tenant_id FROM tenant_memberships WHERE user_id = ?", (u["id"],)).fetchone()
        return str(t["tenant_id"]), str(u["id"])

    def test_role_change_revokes_old_access_token_and_refresh_gets_new_role(self) -> None:
        tid, uid = self._ids()
        s = login(app, self.email)
        self.assertEqual(self.client.get("/api/v1/me", headers=s["h"]).status_code, 200)
        with db_session(tenant_id=tid) as conn:
            ev = set_membership_role(conn, tenant_id=tid, actor_user_id=uid, target_user_id=uid, new_role="member")
        self.assertTrue(ev)
        self.assertEqual(self.client.get("/api/v1/me", headers=s["h"]).status_code, 401)
        r = self.client.post("/api/v1/auth/refresh", json={"refresh_token": s["refresh"]})
        self.assertEqual(r.status_code, 200, r.text)
        new = r.json()["data"]["access_token"]
        me = self.client.get("/api/v1/me", headers={"Authorization": f"Bearer {new}"})
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["data"]["memberships"][0]["role"], "member")
        with db_session(tenant_id=tid) as conn:
            a = conn.execute("SELECT metadata FROM audit_events WHERE action = 'member.role_changed' AND tenant_id = ?", (tid,)).fetchone()
        self.assertIn("member", str(a["metadata"]))

    def test_same_role_is_noop_and_bad_role_rejected(self) -> None:
        tid, uid = self._ids()
        with db_session() as conn:
            cur = conn.execute("SELECT role, token_version FROM tenant_memberships m JOIN users u ON u.id = m.user_id WHERE m.user_id = ?", (uid,)).fetchone()
        with db_session(tenant_id=tid) as conn:
            self.assertIsNone(set_membership_role(conn, tenant_id=tid, actor_user_id=uid, target_user_id=uid, new_role=str(cur["role"])))
            with self.assertRaises(ValueError):
                set_membership_role(conn, tenant_id=tid, actor_user_id=uid, target_user_id=uid, new_role="root")
            with self.assertRaises(LookupError):
                set_membership_role(conn, tenant_id=tid, actor_user_id=uid, target_user_id="00000000-0000-0000-0000-000000000000", new_role="admin")
        with db_session() as conn:
            after = conn.execute("SELECT token_version FROM users WHERE id = ?", (uid,)).fetchone()
        self.assertEqual(after["token_version"], cur["token_version"])


if __name__ == "__main__":
    unittest.main()
