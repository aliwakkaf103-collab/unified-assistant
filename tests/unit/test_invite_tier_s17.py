"""S17: invites carry an intended access tier (default chat_user); accepting an invite sets it, with an audit event."""
from __future__ import annotations

import importlib.util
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
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import get_connection, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter, password_reset_request_limiter  # noqa: E402

OWNER_EMAIL = "owner@ai-platform.local"
_PW = "Strong-Invite-Tier-2026!"


class TestInviteTier(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        password_reset_request_limiter.reset()  # registration-code requests share this per-IP limiter
        cls._saved = {k: os.environ.get(k) for k in ("A30_LOCKDOWN", "A30_LOCKDOWN_ALLOWED_EMAILS", "DATABASE_URL", "APP_ENV")}
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        os.environ["APP_ENV"] = "development"
        os.environ["A30_LOCKDOWN"] = "true"
        os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = OWNER_EMAIL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        res = cls.client.post("/api/v1/auth/session", json={"email": OWNER_EMAIL, "password": "Admin123!"})
        assert res.status_code == 200, res.text
        cls.owner_hdrs = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        password_reset_request_limiter.reset()  # registration-code requests share this per-IP limiter
        for k, v in cls._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _invite(self, **body):
        return self.client.post("/api/v1/admin/invites", json=body, headers=self.owner_hdrs)

    def _code_for(self, email: str, invite: str) -> str:
        import app.auth_api as main_mod

        sent: dict[str, str] = {}

        def fake(conn, *, recipient, display_name, code, purpose="login"):
            sent["code"] = code
            return "log"

        orig = main_mod.deliver_login_code
        main_mod.deliver_login_code = fake
        try:
            r = self.client.post("/api/v1/auth/register/code", json={"email": email, "invite_code": invite})
            self.assertEqual(r.status_code, 202, r.text)
        finally:
            main_mod.deliver_login_code = orig
        return sent["code"]

    def _register(self, email: str, slug: str, invite: str):
        code = self._code_for(email, invite)
        return self.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": _PW, "display_name": "I", "tenant_name": "I WS", "tenant_slug": slug, "invite_code": invite, "email_code": code},
        )

    def _tier(self, email: str) -> str:
        conn = get_connection(os.environ["DATABASE_URL"], pooled=False)
        try:
            return conn.execute("SELECT access_tier FROM users WHERE email = ?", (email,)).fetchone()["access_tier"]
        finally:
            conn.close()

    def _tier_events(self, email: str):
        conn = get_connection(os.environ["DATABASE_URL"], pooled=False)
        try:
            rows = conn.execute(
                "SELECT a.action, a.actor_type, a.metadata FROM audit_events a JOIN users u ON u.id = a.resource_id WHERE u.email = ? AND a.action LIKE ?",
                (email, "tier.%"),  # literal % breaks the qmark->pyformat translator on PG
            ).fetchall()
        finally:
            conn.close()
        # metadata is jsonb (dict) on PG, text on SQLite; normalize to text
        return [(r["action"], r["actor_type"], r["metadata"] if isinstance(r["metadata"], str) else json.dumps(r["metadata"])) for r in rows]

    def test_default_invite_tier_is_chat_user(self):
        r = self._invite()
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["data"]["access_tier"], "chat_user")
        self.assertEqual(self._register("inv-default@example.test", "inv-default", r.json()["data"]["code"]).status_code, 201)
        self.assertEqual(self._tier("inv-default@example.test"), "chat_user")
        self.assertEqual(self._tier_events("inv-default@example.test"), [])  # no change, no event

    def test_subscriber_invite_sets_tier_and_audits(self):
        r = self._invite(access_tier="subscriber")
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(self._register("inv-sub@example.test", "inv-sub", r.json()["data"]["code"]).status_code, 201)
        self.assertEqual(self._tier("inv-sub@example.test"), "subscriber")
        ev = self._tier_events("inv-sub@example.test")
        self.assertEqual(len(ev), 1)
        self.assertEqual((ev[0][0], ev[0][1]), ("tier.granted", "user"))
        self.assertEqual(json.loads(ev[0][2])["new_tier"], "subscriber")

    def test_super_admin_cannot_be_granted_by_invite(self):
        self.assertEqual(self._invite(access_tier="super_admin").status_code, 422)
        self.assertEqual(self._invite(access_tier="root").status_code, 422)

    def test_legacy_invite_without_tier_value_gets_chat_user(self):
        r = self._invite()
        code = r.json()["data"]["code"]
        conn = get_connection(os.environ["DATABASE_URL"], pooled=False)
        try:
            conn.execute("UPDATE invite_codes SET access_tier = NULL WHERE id = ?", (r.json()["data"]["id"],))
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(self._register("inv-legacy@example.test", "inv-legacy", code).status_code, 201)
        self.assertEqual(self._tier("inv-legacy@example.test"), "chat_user")

    def test_list_invites_shows_tier(self):
        self._invite(access_tier="subscriber")
        items = self.client.get("/api/v1/admin/invites", headers=self.owner_hdrs).json()["data"]["items"]
        self.assertTrue(all("access_tier" in i for i in items))

    def test_non_owner_cannot_create_invite(self):
        other = "inv-nonowner@example.test"
        code = self._invite().json()["data"]["code"]
        self.assertEqual(self._register(other, "inv-nonowner", code).status_code, 201)
        tok = self.client.post("/api/v1/auth/session", json={"email": other, "password": _PW}).json()["data"]["access_token"]
        r = self.client.post("/api/v1/admin/invites", json={"access_tier": "subscriber"}, headers={"Authorization": f"Bearer {tok}"})
        self.assertEqual(r.status_code, 403)

    def test_migration_0032_shape(self):
        spec = importlib.util.spec_from_file_location("m0032", ROOT_DIR / "migrations/versions/0032_invite_tier.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertEqual((m.revision, m.down_revision), ("0032_invite_tier", "0031_task_templates"))
        from unittest.mock import patch

        with patch.object(m.op, "execute") as ex:
            m.upgrade()
        sql = " ".join(str(c.args[0]) for c in ex.call_args_list)
        self.assertIn("ADD COLUMN IF NOT EXISTS access_tier TEXT NULL DEFAULT 'chat_user'", sql)
        self.assertIn("access_tier IS NULL OR", sql)  # compatible with existing NULL rows
        self.assertNotIn("UPDATE users", sql)  # no ADR-0002 backfill


if __name__ == "__main__":
    unittest.main()
