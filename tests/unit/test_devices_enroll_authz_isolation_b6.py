"""Device enroll: validation, capabilities/shizuku round trip, role gating (reviewer cannot write, can not even read), audit event and tenant isolation of the list."""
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


class TestDevices(ApiCase):
    def _set_role(self, hdrs, role: str) -> None:
        me = self.req("GET", "/api/v1/me", hdrs=hdrs).json()["data"]
        uid, tid = me["user"]["id"], me["active_tenant_id"]
        with db_session() as conn:
            conn.set_user_context(uid)
            conn.set_tenant_context(tid)  # PG: RLS filters the UPDATE to 0 rows without it
            conn.execute("UPDATE tenant_memberships SET role = ? WHERE user_id = ? AND tenant_id = ?", (role, uid, tid))

    def _enroll(self, hdrs=None, **over):
        body = {"platform": "android", "device_name": "Pixel", "model": "P7", "os_version": "15", "capabilities": {"camera": True, "tags": ["a", "b"]}, "shizuku_available": True}
        body.update(over)
        return self.req("POST", "/api/v1/devices/enroll", hdrs=hdrs, json=body)

    def test_enroll_round_trips_capabilities_and_flags(self) -> None:
        r = self._enroll()
        self.assertEqual(r.status_code, 201, r.text)
        d = r.json()["data"]
        self.assertEqual((d["platform"], d["device_name"], d["status"]), ("android", "Pixel", "active"))
        listed = {i["id"]: i for i in self.req("GET", "/api/v1/devices").json()["data"]["items"]}[d["id"]]
        self.assertEqual(listed["capabilities"], {"camera": True, "tags": ["a", "b"]})
        self.assertIs(listed["shizuku_available"], True)
        plain = self._enroll(shizuku_available=False, capabilities={}).json()["data"]["id"]
        row = {i["id"]: i for i in self.req("GET", "/api/v1/devices").json()["data"]["items"]}[plain]
        self.assertIs(row["shizuku_available"], False)
        self.assertEqual(row["capabilities"], {})

    def test_validation(self) -> None:
        for over in ({"platform": "ios"}, {"device_name": ""}, {"device_name": "x" * 121}, {"capabilities": "no"}):
            r = self._enroll(**over)
            self.assertEqual(r.status_code, 422, f"{over}: {r.text}")
            self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(self._enroll(platform="web", device_name="x" * 120).status_code, 201)

    def test_list_is_tenant_scoped(self) -> None:
        mine = self._enroll(device_name="mine-only").json()["data"]["id"]
        theirs = self._enroll(hdrs=self.hdrs[1], device_name="theirs-only").json()["data"]["id"]
        a = {i["id"] for i in self.req("GET", "/api/v1/devices").json()["data"]["items"]}
        b = {i["id"] for i in self.req("GET", "/api/v1/devices", hdrs=self.hdrs[1]).json()["data"]["items"]}
        self.assertIn(mine, a)
        self.assertNotIn(theirs, a)
        self.assertIn(theirs, b)
        self.assertNotIn(mine, b)

    def test_enroll_is_audited(self) -> None:
        did = self._enroll().json()["data"]["id"]
        events = self.req("GET", "/api/v1/audit/events?action=device.enrolled&limit=100").json()["data"]["items"]
        self.assertIn(did, {e["resource_id"] for e in events})

    def test_role_gating(self) -> None:
        # reviewer has neither device:read nor device:write
        self._set_role(self.hdrs[1], "reviewer")
        self.assertEqual(self.req("GET", "/api/v1/devices", hdrs=self.hdrs[1]).status_code, 403)
        r = self._enroll(hdrs=self.hdrs[1])
        self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual(r.json()["error"]["code"], "POLICY_DENIED")
        # developer can read but not enroll
        self._set_role(self.hdrs[1], "developer")
        self.assertEqual(self.req("GET", "/api/v1/devices", hdrs=self.hdrs[1]).status_code, 200)
        self.assertEqual(self._enroll(hdrs=self.hdrs[1]).status_code, 403)
        # member can enroll
        self._set_role(self.hdrs[1], "member")
        self.assertEqual(self._enroll(hdrs=self.hdrs[1]).status_code, 201)
        self._set_role(self.hdrs[1], "owner")

    def test_unauthenticated(self) -> None:
        c = TestClient(app, raise_server_exceptions=False)
        self.assertEqual(c.get("/api/v1/devices").status_code, 401)
        self.assertEqual(c.post("/api/v1/devices/enroll", json={"platform": "web", "device_name": "x"}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
