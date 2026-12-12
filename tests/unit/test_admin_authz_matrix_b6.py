"""Authorization matrix for the owner-only /admin endpoints plus the two public
status endpoints. Previously only invite create/list had coverage; accounts,
health, email-log, account delete, invite revoke and gmail send were untested."""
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
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

OWNER_EMAIL = "owner@ai-platform.local"
_PW = "Strong-Admin-Matrix-2026!"
_UUID = "99999999-8888-7777-6666-555555555555"
_ENV = ("DATABASE_URL", "A30_LOCKDOWN", "A30_LOCKDOWN_ALLOWED_EMAILS")


class TestAdminAuthzMatrix(unittest.TestCase):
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
        res = cls.client.post("/api/v1/auth/session", json={"email": OWNER_EMAIL, "password": "Admin123!"})
        assert res.status_code == 200, res.text
        cls.owner = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": "plain@example.test", "password": _PW, "display_name": "Plain", "tenant_name": "Plain WS", "tenant_slug": "plain-ws"},
        )
        assert reg.status_code == 201, reg.text
        cls.plain_id = reg.json()["data"]["user"]["id"] if "user" in reg.json().get("data", {}) else None
        login = cls.client.post("/api/v1/auth/session", json={"email": "plain@example.test", "password": _PW})
        assert login.status_code == 200, login.text
        cls.plain = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        for k, v in cls._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    ENDPOINTS = [
        ("GET", "/api/v1/admin/accounts", None),
        ("GET", "/api/v1/admin/health", None),
        ("GET", "/api/v1/admin/email-log", None),
        ("POST", "/api/v1/admin/email-log/retry-failed", None),
        ("GET", "/api/v1/admin/invites", None),
        ("POST", "/api/v1/admin/invites", {"note": "x", "max_uses": 1}),
        ("POST", f"/api/v1/admin/invites/{_UUID}/revoke", None),
        ("DELETE", f"/api/v1/admin/accounts/{_UUID}", None),
        ("POST", "/api/v1/admin/gmail/send", {"to": "someone@example.test", "subject": "s", "body": "b"}),
    ]

    def _call(self, method, path, body, headers):
        return self.client.request(method, path, json=body, headers=headers or {})

    def test_unauthenticated_gets_401_envelope_everywhere(self) -> None:
        for method, path, body in self.ENDPOINTS:
            r = TestClient(app, raise_server_exceptions=False).request(method, path, json=body)
            self.assertEqual(r.status_code, 401, f"{method} {path}: {r.text}")
            self.assertIn("error", r.json(), path)
            self.assertIn("request_id", r.json()["meta"], path)

    def test_non_owner_gets_403_policy_denied_everywhere(self) -> None:
        for method, path, body in self.ENDPOINTS:
            r = self._call(method, path, body, self.plain)
            self.assertEqual(r.status_code, 403, f"{method} {path}: {r.text}")
            self.assertEqual(r.json()["error"]["code"], "POLICY_DENIED", path)

    def test_owner_reads_accounts_health_and_email_log(self) -> None:
        r = self.client.get("/api/v1/admin/accounts", headers=self.owner)
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()["data"]
        emails = {a["email"] for a in data["accounts"]}
        self.assertEqual(data["count"], len(data["accounts"]))
        self.assertTrue({OWNER_EMAIL, "plain@example.test"} <= emails)
        for a in data["accounts"]:
            self.assertNotIn("password_hash", a)

        r = self.client.get("/api/v1/admin/health", headers=self.owner)
        self.assertEqual(r.status_code, 200, r.text)
        h = r.json()["data"]
        self.assertEqual(h["status"], "ok")
        self.assertGreaterEqual(h["accounts"], 2)
        self.assertEqual(set(h["tasks"]), {"by_status", "completed_24h", "failed_24h", "last_completed_at"})

        r = self.client.get("/api/v1/admin/email-log", headers=self.owner)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["data"]["count"], len(r.json()["data"]["deliveries"]))

    def test_delete_account_guards(self) -> None:
        # malformed id -> 400 (not a 500 on Postgres)
        r = self.client.delete("/api/v1/admin/accounts/not-a-uuid", headers=self.owner)
        self.assertEqual(r.status_code, 400, r.text)
        # unknown id -> 404
        r = self.client.delete(f"/api/v1/admin/accounts/{_UUID}", headers=self.owner)
        self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(r.json()["error"]["code"], "NOT_FOUND")
        # the owner can never delete an allowlisted account (incl. themselves)
        accounts = self.client.get("/api/v1/admin/accounts", headers=self.owner).json()["data"]["accounts"]
        owner_id = next(a["id"] for a in accounts if a["email"] == OWNER_EMAIL)
        r = self.client.delete(f"/api/v1/admin/accounts/{owner_id}", headers=self.owner)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(r.json()["error"]["code"], "CONFLICT")

    def test_revoke_invite_validates_id_and_marks_revoked(self) -> None:
        r = self.client.post("/api/v1/admin/invites/nope/revoke", headers=self.owner)
        self.assertEqual(r.status_code, 400, r.text)
        created = self.client.post("/api/v1/admin/invites", json={"note": "rev", "max_uses": 1}, headers=self.owner)
        self.assertEqual(created.status_code, 201, created.text)
        iid = created.json()["data"]["id"]
        r = self.client.post(f"/api/v1/admin/invites/{iid}/revoke", headers=self.owner)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["data"]["revoked_at"])
        listed = self.client.get("/api/v1/admin/invites", headers=self.owner).json()["data"]["items"]
        row = next(i for i in listed if i["id"] == iid)
        self.assertTrue(row["revoked_at"])
        # the raw code is never listed
        self.assertNotIn("code", row)

    def test_revoke_invite_p26_status_audit_and_404(self) -> None:
        import uuid
        r = self.client.post(f"/api/v1/admin/invites/{uuid.uuid4()}/revoke", headers=self.owner)
        self.assertEqual(r.status_code, 404, r.text)
        created = self.client.post("/api/v1/admin/invites", json={"note": "p26", "max_uses": 1}, headers=self.owner)
        iid = created.json()["data"]["id"]
        listed = self.client.get("/api/v1/admin/invites", headers=self.owner).json()["data"]["items"]
        self.assertEqual(next(i for i in listed if i["id"] == iid)["status"], "active")
        self.assertEqual(self.client.post(f"/api/v1/admin/invites/{iid}/revoke", headers=self.owner).status_code, 200)
        # second revoke is idempotent
        self.assertEqual(self.client.post(f"/api/v1/admin/invites/{iid}/revoke", headers=self.owner).status_code, 200)
        listed = self.client.get("/api/v1/admin/invites", headers=self.owner).json()["data"]["items"]
        self.assertEqual(next(i for i in listed if i["id"] == iid)["status"], "revoked")
        from app.db import db_session
        with db_session() as conn:
            n = conn.execute("SELECT COUNT(*) AS n FROM audit_events WHERE action = 'invite.revoked' AND resource_id = ?", (iid,)).fetchone()["n"]
        self.assertEqual(n, 1)

    def test_gmail_send_rejects_bad_recipient_before_owner_check(self) -> None:
        r = self.client.post("/api/v1/admin/gmail/send", json={"to": "no-at-sign", "subject": "s", "body": "b"}, headers=self.owner)
        self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")

    def test_public_status_and_analytics_need_no_auth(self) -> None:
        r = self.client.get("/api/v1/public/status")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIs(r.json()["data"]["frozen"], False)
        os.environ["A30_LOCKDOWN"] = "true"
        try:
            self.assertIs(self.client.get("/api/v1/public/status").json()["data"]["frozen"], True)
        finally:
            os.environ["A30_LOCKDOWN"] = "false"
        r = self.client.get("/api/v1/analytics/config")
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual(set(d), {"enabled", "project_token", "host"})
        self.assertEqual(d["enabled"], bool(d["project_token"]))


if __name__ == "__main__":
    unittest.main()
