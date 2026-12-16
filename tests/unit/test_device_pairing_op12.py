"""Op 12 device pairing: one-time code, commands-only device token, revoke, isolation."""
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

_PW = "Strong-Op12-Password-2026!"


def _register(client: TestClient, slug: str) -> dict[str, str]:
    email = f"{slug}@example.test"
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"})
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


class TestDevicePairing(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.a = _register(cls.client, "pairalpha")
        cls.b = _register(cls.client, "pairbeta")

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def setUp(self) -> None:
        auth_rate_limiter.reset()

    def req(self, method, path, hdrs=None, **kw):
        return TestClient(app, raise_server_exceptions=False).request(method, path, headers=hdrs or {}, **kw)

    def _device(self, hdrs=None) -> str:
        r = self.req("POST", "/api/v1/devices/enroll", hdrs or self.a, json={"platform": "android", "device_name": "A30"})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def _pair(self, device_id: str, slug="pairalpha-ws"):
        code = self.req("POST", f"/api/v1/devices/{device_id}/pairing-code", self.a).json()["data"]["code"]
        r = self.req("POST", "/api/v1/devices/pair", json={"tenant_slug": slug, "code": code})
        return code, r

    def test_full_flow_code_is_one_time(self) -> None:
        did = self._device()
        code, r = self._pair(did)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual((d["device_id"], d["scope"]), (did, "commands"))
        self.assertTrue(d["device_token"].startswith("dvt."))
        self.assertEqual(self.req("POST", f"/api/v1/devices/{did}/pairing-code", self.a).json()["data"]["tenant_slug"], "pairalpha-ws")
        again = self.req("POST", "/api/v1/devices/pair", json={"tenant_slug": "pairalpha-ws", "code": code})
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.json()["error"]["code"], "INVALID_PAIRING_CODE")
        # lowercase / no-dash form of a live code works the same way
        code2 = self.req("POST", f"/api/v1/devices/{did}/pairing-code", self.a).json()["data"]["code"]
        self.assertEqual(self.req("POST", "/api/v1/devices/pair", json={"tenant_slug": "pairalpha-ws", "code": code2.replace("-", "").lower()}).status_code, 200)

    def test_new_code_replaces_old_and_wrong_tenant_fails(self) -> None:
        did = self._device()
        c1 = self.req("POST", f"/api/v1/devices/{did}/pairing-code", self.a).json()["data"]["code"]
        c2 = self.req("POST", f"/api/v1/devices/{did}/pairing-code", self.a).json()["data"]["code"]
        self.assertEqual(self.req("POST", "/api/v1/devices/pair", json={"tenant_slug": "pairalpha-ws", "code": c1}).status_code, 400)
        self.assertEqual(self.req("POST", "/api/v1/devices/pair", json={"tenant_slug": "pairbeta-ws", "code": c2}).status_code, 400)
        self.assertEqual(self.req("POST", "/api/v1/devices/pair", json={"tenant_slug": "nope", "code": c2}).status_code, 400)
        self.assertEqual(self.req("POST", "/api/v1/devices/pair", json={"tenant_slug": "pairalpha-ws", "code": c2}).status_code, 200)

    def test_expired_code_rejected(self) -> None:
        did = self._device()
        code = self.req("POST", f"/api/v1/devices/{did}/pairing-code", self.a).json()["data"]["code"]
        with db_session() as conn:
            conn.execute("UPDATE device_pairing_codes SET expires_at = '2000-01-01T00:00:00Z' WHERE device_id = ?", (did,))
        self.assertEqual(self.req("POST", "/api/v1/devices/pair", json={"tenant_slug": "pairalpha-ws", "code": code}).status_code, 400)

    def test_code_and_token_stored_hashed_only(self) -> None:
        did = self._device()
        code, r = self._pair(did)
        token = r.json()["data"]["device_token"]
        with db_session() as conn:
            blob = " ".join(str(dict(x)) for x in conn.execute("SELECT * FROM device_pairing_codes").fetchall() + conn.execute("SELECT * FROM device_tokens").fetchall())
        self.assertNotIn(token, blob)
        self.assertNotIn(code.replace("-", ""), blob)

    def test_token_is_commands_only(self) -> None:
        did = self._device()
        token = self._pair(did)[1].json()["data"]["device_token"]
        h = {"Authorization": f"Bearer {token}"}
        self.assertEqual(self.req("GET", "/api/v1/device/commands", h).status_code, 200)
        # refused on every user-scoped route, including device ones
        for method, path in (("GET", "/api/v1/devices"), ("GET", "/api/v1/me"), ("POST", f"/api/v1/devices/{did}/pairing-code"), ("POST", f"/api/v1/devices/{did}/revoke"), ("GET", "/api/v1/projects")):
            self.assertEqual(self.req(method, path, h).status_code, 401, path)
        # and a user JWT does not work on the device route
        self.assertEqual(self.req("GET", "/api/v1/device/commands", self.a).status_code, 401)
        self.assertEqual(self.req("GET", "/api/v1/device/commands").status_code, 401)
        self.assertEqual(self.req("GET", "/api/v1/device/commands", {"Authorization": "Bearer dvt.not-a-uuid.x"}).status_code, 401)

    def test_command_round_trip_and_isolation(self) -> None:
        did = self._device()
        token = self._pair(did)[1].json()["data"]["device_token"]
        h = {"Authorization": f"Bearer {token}"}
        q = self.req("POST", f"/api/v1/devices/{did}/commands", self.a, json={"kind": "device.ping", "payload": {"n": 1}})
        self.assertEqual(q.status_code, 201, q.text)
        cid = q.json()["data"]["id"]
        self.assertEqual(self.req("POST", f"/api/v1/devices/{did}/commands", self.a, json={"kind": "Bad Kind!"}).status_code, 422)
        self.assertEqual(self.req("POST", f"/api/v1/devices/{did}/commands", self.b, json={"kind": "device.ping"}).status_code, 404)
        polled = self.req("GET", "/api/v1/device/commands", h).json()["data"]["items"]
        self.assertEqual([(c["id"], c["kind"], c["payload"]) for c in polled], [(cid, "device.ping", {"n": 1})])
        self.assertEqual(self.req("GET", "/api/v1/device/commands", h).json()["data"]["items"], [])
        res = self.req("POST", f"/api/v1/device/commands/{cid}/result", h, json={"status": "done", "result": {"ok": True}})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self.req("POST", f"/api/v1/device/commands/{cid}/result", h, json={"status": "done"}).status_code, 404)
        listed = self.req("GET", f"/api/v1/devices/{did}/commands", self.a).json()["data"]["items"]
        self.assertEqual((listed[0]["status"], listed[0]["result"]), ("done", {"ok": True}))
        # another tenant's device token cannot see or answer this device's commands
        other = self._device(self.b)
        code = self.req("POST", f"/api/v1/devices/{other}/pairing-code", self.b).json()["data"]["code"]
        tb = self.req("POST", "/api/v1/devices/pair", json={"tenant_slug": "pairbeta-ws", "code": code}).json()["data"]["device_token"]
        self.assertEqual(self.req("GET", "/api/v1/device/commands", {"Authorization": f"Bearer {tb}"}).json()["data"]["items"], [])

    def test_revoke_kills_token_and_blocks_repair(self) -> None:
        did = self._device()
        code, r = self._pair(did)
        token = r.json()["data"]["device_token"]
        h = {"Authorization": f"Bearer {token}"}
        self.assertEqual(self.req("GET", "/api/v1/devices/pairing-status", self.a).json()["data"]["items"][did]["paired"], True)
        self.assertEqual(self.req("POST", f"/api/v1/devices/{did}/revoke", self.b).status_code, 404)
        rv = self.req("POST", f"/api/v1/devices/{did}/revoke", self.a)
        self.assertEqual(rv.status_code, 200, rv.text)
        self.assertEqual((rv.json()["data"]["status"], rv.json()["data"]["tokens_revoked"]), ("revoked", 1))
        self.assertEqual(self.req("GET", "/api/v1/device/commands", h).status_code, 401)
        self.assertEqual(self.req("POST", f"/api/v1/devices/{did}/pairing-code", self.a).status_code, 409)
        self.assertEqual(self.req("POST", f"/api/v1/devices/{did}/commands", self.a, json={"kind": "device.ping"}).status_code, 409)
        self.assertNotIn(did, self.req("GET", "/api/v1/devices/pairing-status", self.a).json()["data"]["items"])
        listed = {i["id"]: i for i in self.req("GET", "/api/v1/devices", self.a).json()["data"]["items"]}
        self.assertEqual(listed[did]["status"], "revoked")
        events = self.req("GET", "/api/v1/audit/events?action=device.revoked&limit=100", self.a).json()["data"]["items"]
        self.assertIn(did, {e["resource_id"] for e in events})

    def test_pair_is_rate_limited(self) -> None:
        codes = [self.req("POST", "/api/v1/devices/pair", json={"tenant_slug": "pairalpha-ws", "code": "AAAA-BBBB"}).status_code for _ in range(12)]
        self.assertEqual(codes[:10], [400] * 10)
        self.assertEqual(codes[10], 429)

    def test_pairing_requires_auth_and_valid_device(self) -> None:
        did = self._device()
        self.assertEqual(self.req("POST", f"/api/v1/devices/{did}/pairing-code").status_code, 401)
        self.assertEqual(self.req("POST", "/api/v1/devices/not-a-uuid/pairing-code", self.a).status_code, 404)
        self.assertEqual(self.req("POST", f"/api/v1/devices/{did}/pairing-code", self.b).status_code, 404)
