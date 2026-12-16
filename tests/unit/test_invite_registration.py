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
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"
# Lockdown env is pinned in setUpClass and restored in tearDownClass so this
# module does not leak lockdown state into the rest of the suite.

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

OWNER_EMAIL = "owner@ai-platform.local"


class TestInviteRegistration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # Other test modules may flip these at import time; pin them at run time.
        # This class makes many auth calls; do not let them exhaust the shared
        # per-IP buckets for the rest of the suite.
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        cls._saved_lockdown = os.environ.get("A30_LOCKDOWN")
        cls._saved_allowlist = os.environ.get("A30_LOCKDOWN_ALLOWED_EMAILS")
        os.environ["A30_LOCKDOWN"] = "true"
        os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = "owner@ai-platform.local"
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)
        res = cls.client.post("/api/v1/auth/session", json={"email": OWNER_EMAIL, "password": "Admin123!"})
        assert res.status_code == 200, res.text
        cls.owner_hdrs = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        if cls._saved_lockdown is None:
            os.environ.pop("A30_LOCKDOWN", None)
        else:
            os.environ["A30_LOCKDOWN"] = cls._saved_lockdown
        if cls._saved_allowlist is None:
            os.environ.pop("A30_LOCKDOWN_ALLOWED_EMAILS", None)
        else:
            os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = cls._saved_allowlist
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _request_code(self, email: str, invite: str) -> str | None:
        """Ask for a registration code; capture it through the mail seam (no real send)."""
        import app.auth_api as main_mod

        sent: dict[str, str] = {}

        def fake_deliver(conn, *, recipient, display_name, code, purpose="login"):
            sent["code"] = code
            sent["purpose"] = purpose
            return "log"

        original = main_mod.deliver_login_code
        main_mod.deliver_login_code = fake_deliver
        try:
            res = self.client.post("/api/v1/auth/register/code", json={"email": email, "invite_code": invite})
            self.assertEqual(res.status_code, 202, res.text)
        finally:
            main_mod.deliver_login_code = original
        if sent:
            self.assertEqual(sent["purpose"], "register")
        return sent.get("code")

    def _request_code_no_invite(self, email: str) -> str | None:
        import app.auth_api as main_mod

        sent: dict[str, str] = {}

        def fake_deliver(conn, *, recipient, display_name, code, purpose="login"):
            sent["code"] = code
            return "log"

        original = main_mod.deliver_login_code
        main_mod.deliver_login_code = fake_deliver
        try:
            res = self.client.post("/api/v1/auth/register/code", json={"email": email})
            self.assertEqual(res.status_code, 202, res.text)
        finally:
            main_mod.deliver_login_code = original
        return sent.get("code")

    def _register(self, email: str, slug: str, invite: str | None = None, verified: bool = True):
        email_code = self._request_code(email, invite) if (invite and verified) else None
        payload = {
            "email": email,
            "password": "Strong-Invite-Password-2026!",
            "display_name": "Invited User",
            "tenant_name": "Invited Workspace",
            "tenant_slug": slug,
        }
        if invite:
            payload["invite_code"] = invite
        if email_code:
            payload["email_code"] = email_code
        return self.client.post("/api/v1/auth/register", json=payload)

    def test_01_registration_closed_without_invite(self) -> None:
        res = self._register("stranger@example.test", "stranger-ws")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.json()["error"]["code"], "REGISTRATION_CLOSED")

    def test_02_owner_creates_invite_and_guest_registers(self) -> None:
        created = self.client.post(
            "/api/v1/admin/invites", json={"max_uses": 1, "note": "family"}, headers=self.owner_hdrs
        )
        self.assertEqual(created.status_code, 201, created.text)
        code = created.json()["data"]["code"]

        res = self._register("sister@example.test", "sister-ws", invite=code)
        self.assertEqual(res.status_code, 201, res.text)

        # The invited account logs in and calls authed endpoints despite the lockdown.
        login = self.client.post("/api/v1/auth/session", json={"email": "sister@example.test", "password": "Strong-Invite-Password-2026!"})
        self.assertEqual(login.status_code, 200, login.text)
        token = login.json()["data"]["access_token"]
        projects = self.client.get("/api/v1/projects", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(projects.status_code, 200, projects.text)

    def test_03_invite_single_use_enforced(self) -> None:
        created = self.client.post("/api/v1/admin/invites", json={"max_uses": 1}, headers=self.owner_hdrs)
        code = created.json()["data"]["code"]
        first = self._register("guest1@example.test", "guest1-ws", invite=code)
        self.assertEqual(first.status_code, 201, first.text)
        second = self._register("guest2@example.test", "guest2-ws", invite=code)
        self.assertEqual(second.status_code, 403)
        self.assertEqual(second.json()["error"]["code"], "REGISTRATION_CLOSED")

    def test_04_bad_invite_rejected(self) -> None:
        res = self._register("guest3@example.test", "guest3-ws", invite="not-a-real-code")
        self.assertEqual(res.status_code, 403)

    def test_05_revoked_invite_rejected(self) -> None:
        created = self.client.post("/api/v1/admin/invites", json={"max_uses": 5}, headers=self.owner_hdrs)
        data = created.json()["data"]
        revoked = self.client.post(f"/api/v1/admin/invites/{data['id']}/revoke", headers=self.owner_hdrs)
        self.assertEqual(revoked.status_code, 200)
        res = self._register("guest4@example.test", "guest4-ws", invite=data["code"])
        self.assertEqual(res.status_code, 403)

    def test_08_invite_registration_requires_email_code(self) -> None:
        created = self.client.post("/api/v1/admin/invites", json={"max_uses": 3}, headers=self.owner_hdrs)
        code = created.json()["data"]["code"]
        # No code at all: refused.
        res = self._register("nocode@example.test", "nocode-ws", invite=code, verified=False)
        self.assertEqual(res.status_code, 403, res.text)
        self.assertEqual(res.json()["error"]["code"], "EMAIL_VERIFICATION_REQUIRED")
        # Wrong code: refused.
        self._request_code("wrongcode@example.test", code)
        bad = self.client.post("/api/v1/auth/register", json={
            "email": "wrongcode@example.test", "password": "Strong-Invite-Password-2026!", "display_name": "X",
            "tenant_name": "Wrong Code", "tenant_slug": "wrongcode-ws", "invite_code": code, "email_code": "000000"})
        self.assertEqual(bad.status_code, 403, bad.text)
        self.assertEqual(bad.json()["error"]["code"], "EMAIL_VERIFICATION_REQUIRED")
        # A code requested for another address does not work for this one.
        other = self._request_code("someone-else@example.test", code)
        mismatch = self.client.post("/api/v1/auth/register", json={
            "email": "wrongcode@example.test", "password": "Strong-Invite-Password-2026!", "display_name": "X",
            "tenant_name": "Wrong Code", "tenant_slug": "wrongcode-ws", "invite_code": code, "email_code": other})
        self.assertEqual(mismatch.status_code, 403, mismatch.text)
        # Correct code works once, then is spent.
        good = self._register("withcode@example.test", "withcode-ws", invite=code)
        self.assertEqual(good.status_code, 201, good.text)
        self.assertEqual(self.client.post("/api/v1/auth/register", json={
            "email": "withcode@example.test", "password": "Strong-Invite-Password-2026!", "display_name": "X",
            "tenant_name": "Again", "tenant_slug": "withcode-ws2", "invite_code": code, "email_code": other}).status_code in (403, 409), True)

    def test_09_two_invited_accounts_are_isolated_and_not_greeted_as_owner(self) -> None:
        def login(email: str) -> dict[str, str]:
            r = self.client.post("/api/v1/auth/session", json={"email": email, "password": "Strong-Invite-Password-2026!"})
            self.assertEqual(r.status_code, 200, r.text)
            return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}

        invs = [self.client.post("/api/v1/admin/invites", json={"max_uses": 1}, headers=self.owner_hdrs).json()["data"]["code"] for _ in range(2)]
        self.assertEqual(self._register("iso-a@example.test", "iso-a-ws", invite=invs[0]).status_code, 201)
        self.assertEqual(self._register("iso-b@example.test", "iso-b-ws", invite=invs[1]).status_code, 201)
        a, b = login("iso-a@example.test"), login("iso-b@example.test")

        me_a = self.client.get("/api/v1/me", headers=a).json()["data"]
        me_b = self.client.get("/api/v1/me", headers=b).json()["data"]
        self.assertNotEqual(str(me_a), str(me_b))
        self.assertIn("iso-a@example.test", str(me_a))
        self.assertNotIn("iso-b@example.test", str(me_a))
        self.assertNotIn(OWNER_EMAIL, str(me_a) + str(me_b))

        proj_a = self.client.get("/api/v1/projects", headers=a).json()["data"]["items"]
        proj_b = self.client.get("/api/v1/projects", headers=b).json()["data"]["items"]
        self.assertEqual(len(proj_a), 1)
        self.assertEqual(len(proj_b), 1)
        self.assertNotEqual(proj_a[0]["id"], proj_b[0]["id"])
        # The owner's data never appears for either guest.
        owner_proj = self.client.get("/api/v1/projects", headers=self.owner_hdrs).json()["data"]["items"]
        owner_ids = {p["id"] for p in owner_proj}
        self.assertFalse(owner_ids & {proj_a[0]["id"], proj_b[0]["id"]})

        for path in ("/api/v1/tasks", "/api/v1/conversations", "/api/v1/memory/search", "/api/v1/documents"):
            ra = self.client.get(path, headers=a)
            rb = self.client.get(path, headers=b)
            if ra.status_code != 200:
                continue
            items_a = ra.json()["data"].get("items", [])
            items_b = rb.json()["data"].get("items", [])
            ids_a = {str(i.get("id")) for i in items_a}
            ids_b = {str(i.get("id")) for i in items_b}
            self.assertFalse(ids_a & ids_b, f"{path} leaked rows between accounts")

        # A task created by A is invisible to B and to the owner.
        pa = proj_a[0]["id"]
        t = self.client.post("/api/v1/tasks", json={"project_id": pa, "title": "A private task", "task_type": "general", "input": {}}, headers=a)
        if t.status_code in (200, 201):
            tid = t.json()["data"]["id"]
            self.assertNotIn(tid, {str(i["id"]) for i in self.client.get("/api/v1/tasks", headers=b).json()["data"]["items"]})
            self.assertNotIn(tid, {str(i["id"]) for i in self.client.get("/api/v1/tasks", headers=self.owner_hdrs).json()["data"]["items"]})

    def test_10_chat_persona_never_names_owner_for_other_users(self) -> None:
        from app.conversations_api import _chat_system_prompt

        # B129: fictional owner display-name fixture (the real first name no longer appears in source).
        prompt = _chat_system_prompt(False, "Sami")
        self.assertNotIn("ليث", prompt)
        self.assertIn("Sami", prompt)
        owner_prompt = _chat_system_prompt(True, "ليث")
        self.assertIn("لليث", owner_prompt)
        self.assertNotIn("صاحب الحساب", owner_prompt)
        fallback_prompt = _chat_system_prompt(True, "")
        self.assertIn("صاحب الحساب", fallback_prompt)
        self.assertNotIn("ليث", fallback_prompt)


    def test_11_open_registration_also_requires_email_code(self) -> None:
        from app.rate_limit import password_reset_request_limiter

        password_reset_request_limiter.reset()
        saved = os.environ.get("A30_REQUIRE_REGISTRATION_CODE")
        saved_lock = os.environ.get("A30_LOCKDOWN")
        os.environ["A30_REQUIRE_REGISTRATION_CODE"] = "true"
        os.environ["A30_LOCKDOWN"] = "false"
        try:
            payload = {"email": "open-reg@example.test", "password": "Strong-Invite-Password-2026!", "display_name": "Open",
                       "tenant_name": "Open WS", "tenant_slug": "open-reg-ws"}
            res = self.client.post("/api/v1/auth/register", json=payload)
            self.assertEqual(res.status_code, 403, res.text)
            self.assertEqual(res.json()["error"]["code"], "EMAIL_VERIFICATION_REQUIRED")
            code = self._request_code_no_invite("open-reg@example.test")
            self.assertTrue(code)
            ok = self.client.post("/api/v1/auth/register", json={**payload, "email_code": code})
            self.assertEqual(ok.status_code, 201, ok.text)
        finally:
            for k, v in (("A30_REQUIRE_REGISTRATION_CODE", saved), ("A30_LOCKDOWN", saved_lock)):
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_12_google_redirect_provisions_verified_account_and_ticket_is_single_use(self) -> None:
        import app.auth_api as m

        env = {"GOOGLE_SIGNIN_CLIENT_ID": "cid", "GOOGLE_SIGNIN_CLIENT_SECRET": "sec",
               "GOOGLE_SIGNIN_REDIRECT_URI": "https://api.test/api/v1/auth/google/callback", "A30_WEB_URL": "https://web.test"}
        saved = {k: os.environ.get(k) for k in (*env, "A30_LOCKDOWN")}
        os.environ.update(env)
        os.environ["A30_LOCKDOWN"] = "false"
        orig = (m.exchange_google_code, m.verify_google_id_token)
        m.exchange_google_code = lambda **kw: {"id_token": "x"}
        m.verify_google_id_token = lambda **kw: {"sub": "g-sub-123", "email": "new.google@example.test", "name": "Gina Google"}
        try:
            from urllib.parse import parse_qs, urlparse
            from app.services.google_signin import issue_state
            from app.services.google_signin import challenge_for
            nonce = "invite-test-nonce"
            state = issue_state(m.settings.secret_key, challenge_for(nonce))
            r = self.client.get(f"/api/v1/auth/google/callback?code=abc&state={state}", follow_redirects=False)
            self.assertEqual(r.status_code, 302, r.text)
            loc = urlparse(r.headers["location"])
            self.assertEqual(f"{loc.scheme}://{loc.netloc}", "https://web.test")
            ticket = parse_qs(loc.query)["gt"][0]
            ex = self.client.post("/api/v1/auth/google/exchange", json={"ticket": ticket, "nonce": nonce})
            self.assertEqual(ex.status_code, 200, ex.text)
            hdr = {"Authorization": f"Bearer {ex.json()['data']['access_token']}"}
            me = self.client.get("/api/v1/me", headers=hdr).json()["data"]
            self.assertEqual(me["user"]["email"], "new.google@example.test")
            self.assertEqual(me["user"]["display_name"], "Gina Google")
            self.assertEqual(len(self.client.get("/api/v1/projects", headers=hdr).json()["data"]["items"]), 1)
            # ticket cannot be replayed
            self.assertEqual(self.client.post("/api/v1/auth/google/exchange", json={"ticket": ticket, "nonce": nonce}).status_code, 401)
            # bad state is rejected and never mints a ticket
            bad = self.client.get("/api/v1/auth/google/callback?code=abc&state=bogus", follow_redirects=False)
            self.assertIn("google_error=state", bad.headers["location"])
            # under lockdown an unknown Google identity is refused
            os.environ["A30_LOCKDOWN"] = "true"
            m.verify_google_id_token = lambda **kw: {"sub": "g-sub-999", "email": "stranger.google@example.test", "name": "S"}
            closed = self.client.get(f"/api/v1/auth/google/callback?code=abc&state={issue_state(m.settings.secret_key, challenge_for(nonce))}", follow_redirects=False)
            self.assertIn("google_error=closed", closed.headers["location"])
        finally:
            m.exchange_google_code, m.verify_google_id_token = orig
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_06_invites_endpoint_is_owner_only(self) -> None:
        # The invited (non-allowlisted) account cannot manage invites.
        login = self.client.post("/api/v1/auth/session", json={"email": "sister@example.test", "password": "Strong-Invite-Password-2026!"})
        hdrs = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        res = self.client.get("/api/v1/admin/invites", headers=hdrs)
        self.assertEqual(res.status_code, 403)
        res = self.client.post("/api/v1/admin/invites", json={}, headers=hdrs)
        self.assertEqual(res.status_code, 403)

    def test_07_list_invites_hides_raw_codes(self) -> None:
        res = self.client.get("/api/v1/admin/invites", headers=self.owner_hdrs)
        self.assertEqual(res.status_code, 200)
        items = res.json()["data"]["items"]
        self.assertTrue(items)
        for item in items:
            self.assertNotIn("code", item)
            self.assertNotIn("code_hash", item)


if __name__ == "__main__":
    unittest.main()
