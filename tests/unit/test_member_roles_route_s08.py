"""S08: PATCH /api/v1/tenants/{t}/members/{u}/role — platform-owner role changes.

Pins: super_admin+allowlist guard, tenant scoping, no self-change, last-owner
protection, instant access-token revocation (token_version bump), demotion
revokes refresh families while promotion keeps them, no-op and error shapes."""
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
from app.db import db_session, init_db  # noqa: E402
from app.helpers import utc_now  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

OWNER_EMAIL = "owner@ai-platform.local"
OWNER_PW = "Admin123!"
_ENV = ("DATABASE_URL", "A30_LOCKDOWN", "A30_LOCKDOWN_ALLOWED_EMAILS")


def _login(client: TestClient, email: str) -> dict:
    r = client.post("/api/v1/auth/session", json={"email": email, "password": OWNER_PW})
    assert r.status_code == 200, r.text
    return {"h": {"Authorization": f"Bearer {r.json()['data']['access_token']}"}, "refresh": r.json()["data"]["refresh_token"]}


class TestMemberRoleRoute(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved = {k: os.environ.get(k) for k in _ENV}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["A30_LOCKDOWN"] = "false"
        os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = OWNER_EMAIL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.owner = _login(cls.client, OWNER_EMAIL)
        with db_session() as conn:
            u = conn.execute("SELECT id FROM users WHERE email = ?", (OWNER_EMAIL,)).fetchone()
            cls.owner_id = str(u["id"])
            t = conn.execute("SELECT tenant_id FROM tenant_memberships WHERE user_id = ?", (cls.owner_id,)).fetchone()
            cls.tid = str(t["tenant_id"])

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        for k in _ENV:
            if cls._saved[k] is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = cls._saved[k]
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _add_member(self, slug: str, role: str = "member") -> tuple[str, str]:
        """Fabricate a second active member of the owner's tenant (same password hash)."""
        email = f"s08route-{slug}@example.test"
        uid = str(uuid4())
        with db_session(tenant_id=self.tid) as conn:
            urow = dict(conn.execute("SELECT * FROM users WHERE id = ?", (self.owner_id,)).fetchone())
            urow.update({"id": uid, "email": email, "access_tier": "chat_user", "token_version": 0})
            cols = ",".join(urow.keys())
            conn.execute(f"INSERT INTO users ({cols}) VALUES ({','.join('?' for _ in urow)})", tuple(urow.values()))
            mrow = dict(conn.execute("SELECT * FROM tenant_memberships WHERE user_id = ? AND tenant_id = ?", (self.owner_id, self.tid)).fetchone())
            mrow.update({"id": str(uuid4()), "user_id": uid, "role": role, "status": "active"})
            mcols = ",".join(mrow.keys())
            conn.execute(f"INSERT INTO tenant_memberships ({mcols}) VALUES ({','.join('?' for _ in mrow)})", tuple(mrow.values()))
        return uid, email

    def _patch(self, uid: str, role: str, headers=None, tid=None):
        return self.client.patch(
            f"/api/v1/tenants/{tid or self.tid}/members/{uid}/role",
            json={"role": role},
            headers=headers or self.owner["h"],
        )

    def test_01_promote_keeps_sessions_and_old_access_token_dies(self) -> None:
        uid, email = self._add_member("promote")
        member = _login(self.client, email)
        r = self._patch(uid, "admin")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()["data"]
        self.assertTrue(body["changed"])
        self.assertEqual((body["old_role"], body["new_role"]), ("member", "admin"))
        self.assertFalse(body["demoted"])
        self.assertTrue(body["audit_event_id"])
        # Access token dies instantly (token_version bump).
        self.assertEqual(self.client.get("/api/v1/me", headers=member["h"]).status_code, 401)
        # Promotion: refresh family survives and mints the new role.
        rr = self.client.post("/api/v1/auth/refresh", json={"refresh_token": member["refresh"]})
        self.assertEqual(rr.status_code, 200, rr.text)
        new_access = rr.json()["data"]["access_token"]
        me = self.client.get("/api/v1/me", headers={"Authorization": f"Bearer {new_access}"})
        self.assertEqual(me.json()["data"]["memberships"][0]["role"], "admin")
        with db_session(tenant_id=self.tid) as conn:
            a = conn.execute("SELECT metadata FROM audit_events WHERE action = 'member.role_changed' AND resource_id = ?", (uid,)).fetchone()
        self.assertIn("admin", str(a["metadata"]))

    def test_02_demote_revokes_refresh_families(self) -> None:
        uid, email = self._add_member("demote", role="admin")
        member = _login(self.client, email)
        r = self._patch(uid, "member")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()["data"]
        self.assertTrue(body["changed"])
        self.assertTrue(body["demoted"])
        self.assertGreaterEqual(body["sessions_revoked"], 1)
        rr = self.client.post("/api/v1/auth/refresh", json={"refresh_token": member["refresh"]})
        self.assertEqual(rr.status_code, 401)

    def test_03_self_change_refused(self) -> None:
        r = self._patch(self.owner_id, "admin")
        self.assertEqual(r.status_code, 403)

    def test_04_last_owner_demotion_refused(self) -> None:
        uid, _ = self._add_member("lastowner", role="owner")
        # Make the target the ONLY active owner; the platform owner keeps route
        # access via the allowlist/tier guard regardless of membership role.
        with db_session(tenant_id=self.tid) as conn:
            conn.execute("UPDATE tenant_memberships SET role = 'admin' WHERE tenant_id = ? AND user_id = ?", (self.tid, self.owner_id))
        try:
            r = self._patch(uid, "member")
            self.assertEqual(r.status_code, 403)
            with db_session(tenant_id=self.tid) as conn:
                role = conn.execute("SELECT role FROM tenant_memberships WHERE tenant_id = ? AND user_id = ?", (self.tid, uid)).fetchone()
            self.assertEqual(str(role["role"]), "owner")
        finally:
            with db_session(tenant_id=self.tid) as conn:
                conn.execute("UPDATE tenant_memberships SET role = 'owner' WHERE tenant_id = ? AND user_id = ?", (self.tid, self.owner_id))

    def test_05_unknown_role_400_non_member_404_noop_unchanged(self) -> None:
        uid, _ = self._add_member("shapes")
        self.assertEqual(self._patch(uid, "root").status_code, 400)
        self.assertEqual(self._patch(str(uuid4()), "admin").status_code, 404)
        r = self._patch(uid, "member")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["data"]["changed"])
        with db_session(tenant_id=self.tid) as conn:
            n = conn.execute("SELECT COUNT(*) AS c FROM audit_events WHERE action = 'member.role_changed' AND resource_id = ?", (uid,)).fetchone()
        self.assertEqual(int(n["c"]), 0)

    def test_06_cross_tenant_and_non_allowlisted_callers_refused(self) -> None:
        uid, _ = self._add_member("guards")
        self.assertEqual(self._patch(uid, "admin", tid=str(uuid4())).status_code, 403)
        # A tenant owner who is NOT on the platform allowlist cannot use the route.
        r = self.client.post(
            "/api/v1/auth/register",
            json={"email": "s08route-plain@example.test", "password": "Strong-Route-2026!", "display_name": "P", "tenant_name": "P WS", "tenant_slug": "s08route-plain"},
        )
        self.assertEqual(r.status_code, 201, r.text)
        lr = self.client.post("/api/v1/auth/session", json={"email": "s08route-plain@example.test", "password": "Strong-Route-2026!"})
        plain = {"Authorization": f"Bearer {lr.json()['data']['access_token']}"}
        r2 = self._patch(uid, "admin", headers=plain)
        self.assertEqual(r2.status_code, 403)

    def test_07_revoke_failure_rolls_back_role_change(self) -> None:
        """A failure inside the refresh-revoke must roll back the role change itself."""
        from unittest import mock

        uid, _ = self._add_member("rollback", role="admin")
        with db_session(tenant_id=self.tid) as conn:
            before = conn.execute(
                "SELECT m.role AS role, u.token_version AS ver FROM tenant_memberships m JOIN users u ON u.id = m.user_id WHERE m.user_id = ?",
                (uid,),
            ).fetchone()
        with mock.patch("app.member_roles_api.revoke_all_for_user_conn", side_effect=RuntimeError("revoke boom")):
            r = self._patch(uid, "member")
        self.assertEqual(r.status_code, 500, r.text)
        with db_session(tenant_id=self.tid) as conn:
            after = conn.execute(
                "SELECT m.role AS role, u.token_version AS ver FROM tenant_memberships m JOIN users u ON u.id = m.user_id WHERE m.user_id = ?",
                (uid,),
            ).fetchone()
            n_audit = conn.execute(
                "SELECT COUNT(*) AS n FROM audit_events WHERE action = 'member.role_changed' AND resource_id = ?",
                (uid,),
            ).fetchone()["n"]
        self.assertEqual((str(after["role"]), int(after["ver"])), (str(before["role"]), int(before["ver"])))
        self.assertEqual(int(n_audit), 0)
        # Retry without the fault succeeds (retry-safe).
        r2 = self._patch(uid, "member")
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertTrue(r2.json()["data"]["changed"])



if __name__ == "__main__":
    unittest.main()
