"""M1 hardening: Ed25519 signatures on device commands."""
from __future__ import annotations

import base64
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
from app import device_signing  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-Sign-Password-2026!"
_SEED = base64.b64encode(bytes(range(32))).decode()


class TestDeviceCommandSigning(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = {k: os.environ.get(k) for k in ("DATABASE_URL", "A30_DEVICE_SIGNING_KEY")}
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        c = TestClient(app, raise_server_exceptions=False)
        reg = c.post("/api/v1/auth/register", json={"email": "signer@example.test", "password": _PW, "display_name": "s", "tenant_name": "Sign WS", "tenant_slug": "sign-ws"})
        assert reg.status_code == 201, reg.text
        tok = c.post("/api/v1/auth/session", json={"email": "signer@example.test", "password": _PW}).json()["data"]["access_token"]
        cls.h = {"Authorization": f"Bearer {tok}"}

    @classmethod
    def tearDownClass(cls) -> None:
        for k, v in cls._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def setUp(self) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()

    def req(self, method, path, hdrs=None, **kw):
        return TestClient(app, raise_server_exceptions=False).request(method, path, headers=hdrs or {}, **kw)

    def _paired(self):
        did = self.req("POST", "/api/v1/devices/enroll", self.h, json={"platform": "android", "device_name": "A30"}).json()["data"]["id"]
        code = self.req("POST", f"/api/v1/devices/{did}/pairing-code", self.h).json()["data"]["code"]
        r = self.req("POST", "/api/v1/devices/pair", json={"tenant_slug": "sign-ws", "code": code})
        self.assertEqual(r.status_code, 200, r.text)
        return did, r.json()["data"]

    def test_signing_off_by_default(self) -> None:
        os.environ.pop("A30_DEVICE_SIGNING_KEY", None)
        did, pair = self._paired()
        self.assertNotIn("signing_public_key", pair)
        self.req("POST", f"/api/v1/devices/{did}/commands", self.h, json={"kind": "device.vibrate", "payload": {"ms": 100}})
        items = self.req("GET", "/api/v1/device/commands", {"Authorization": f"Bearer {pair['device_token']}"}).json()["data"]["items"]
        self.assertEqual(len(items), 1)
        self.assertIsNone(items[0]["signature"])

    def test_signed_command_verifies_and_tamper_fails(self) -> None:
        os.environ["A30_DEVICE_SIGNING_KEY"] = _SEED
        did, pair = self._paired()
        pub = pair["signing_public_key"]
        self.assertEqual(pair["signature_alg"], "ed25519")
        self.assertEqual(pub, device_signing.public_key_b64())
        q = self.req("POST", f"/api/v1/devices/{did}/commands", self.h, json={"kind": "device.notify", "payload": {"title": "hi", "text": "there"}})
        self.assertEqual(q.status_code, 201, q.text)
        items = self.req("GET", "/api/v1/device/commands", {"Authorization": f"Bearer {pair['device_token']}"}).json()["data"]["items"]
        it = items[0]
        fields = dict(tenant_id=it["tenant_id"], device_id=it["device_id"], command_id=it["id"], kind=it["kind"], payload=it["payload"], created_at=it["created_at"])
        self.assertTrue(device_signing.verify_command(pub, it["signature"], **fields))
        self.assertEqual(it["signature_alg"], "ed25519")
        for change in ({"kind": "device.torch"}, {"payload": {"title": "evil", "text": "x"}}, {"device_id": "other"}, {"command_id": "other"}):
            self.assertFalse(device_signing.verify_command(pub, it["signature"], **{**fields, **change}), change)

    def test_bad_key_means_signing_off(self) -> None:
        for bad in ("not-base64!!", base64.b64encode(b"short").decode()):
            os.environ["A30_DEVICE_SIGNING_KEY"] = bad
            self.assertFalse(device_signing.signing_enabled())
            self.assertIsNone(device_signing.public_key_b64())


if __name__ == "__main__":
    unittest.main()
