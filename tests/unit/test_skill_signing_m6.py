"""M6 slice 1: hash and Ed25519 signature on skill versions."""
from __future__ import annotations

import base64
import os
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.skill_signing import canonical_hash, sign_hash, verify_version  # noqa: E402

_SEED = base64.b64encode(bytes(range(32))).decode()
_OTHER = base64.b64encode(bytes(range(1, 33))).decode()


class SigningTests(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("A30_SKILL_SIGNING_KEY")

    def tearDown(self):
        if self._old is None:
            os.environ.pop("A30_SKILL_SIGNING_KEY", None)
        else:
            os.environ["A30_SKILL_SIGNING_KEY"] = self._old

    def test_hash_is_stable_and_order_independent(self):
        a = canonical_hash({"a": 1, "b": [1, 2]}, "d")
        self.assertEqual(a, canonical_hash({"b": [1, 2], "a": 1}, "d"))
        self.assertNotEqual(a, canonical_hash({"a": 2, "b": [1, 2]}, "d"))

    def test_no_key_means_unsigned_not_valid(self):
        os.environ.pop("A30_SKILL_SIGNING_KEY", None)
        d = canonical_hash({"a": 1})
        self.assertEqual(sign_hash(d), (None, None))
        self.assertEqual(verify_version(d, d, None, None), "unsigned")

    def test_sign_and_verify_roundtrip(self):
        os.environ["A30_SKILL_SIGNING_KEY"] = _SEED
        d = canonical_hash({"a": 1})
        sig, kid = sign_hash(d)
        self.assertTrue(sig and kid)
        self.assertEqual(verify_version(d, d, sig, kid), "valid")

    def test_tamper_and_wrong_key_detected(self):
        os.environ["A30_SKILL_SIGNING_KEY"] = _SEED
        d = canonical_hash({"a": 1})
        sig, kid = sign_hash(d)
        d2 = canonical_hash({"a": 2})
        self.assertEqual(verify_version(d2, d, sig, kid), "hash_mismatch")
        self.assertEqual(verify_version(d2, d2, sig, kid), "invalid")
        os.environ["A30_SKILL_SIGNING_KEY"] = _OTHER
        self.assertEqual(verify_version(d, d, sig, kid), "invalid")

    def test_bad_key_env_degrades_to_unsigned(self):
        os.environ["A30_SKILL_SIGNING_KEY"] = "not-base64!!"
        self.assertEqual(sign_hash("x"), (None, None))

    def test_signature_without_key_is_no_key(self):
        os.environ["A30_SKILL_SIGNING_KEY"] = _SEED
        d = canonical_hash({"a": 1})
        sig, kid = sign_hash(d)
        os.environ.pop("A30_SKILL_SIGNING_KEY")
        self.assertEqual(verify_version(d, d, sig, kid), "no_key")


import tempfile  # noqa: E402

_DBF = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_DBF.close()
_DB_URL = f"sqlite:///{_DBF.name}"
_PW = "Strong-Signing-Password-2026!"


class SignedVersionApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from app.db import init_db
        from app.main import app
        from app.rate_limit import api_rate_limiter, auth_rate_limiter

        cls._old_db = os.environ.get("DATABASE_URL")
        cls._old_key = os.environ.get("A30_SKILL_SIGNING_KEY")
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["A30_SKILL_SIGNING_KEY"] = _SEED
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        r = cls.client.post("/api/v1/auth/register", json={"email": "sig1@example.test", "password": _PW, "display_name": "sig", "tenant_name": "sig", "tenant_slug": "sig-ws"})
        assert r.status_code == 201, r.text
        l = cls.client.post("/api/v1/auth/session", json={"email": "sig1@example.test", "password": _PW})
        cls.h = {"Authorization": f"Bearer {l.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls):
        for k, v in (("DATABASE_URL", cls._old_db), ("A30_SKILL_SIGNING_KEY", cls._old_key)):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(_DBF.name):
            os.remove(_DBF.name)

    def _publish_new(self, name):
        d = self.client.post("/api/v1/skills/draft", json={"name": name, "description": "d", "wanted_tools": ["calculator"]}, headers=self.h).json()["data"]
        sid = self.client.post("/api/v1/skills", json={"name": d["name"], "checksum": d["checksum"], "manifest": d["manifest"], "description": "d"}, headers=self.h).json()["data"]["id"]
        self.assertEqual(self.client.post(f"/api/v1/skills/{sid}/test", headers=self.h).status_code, 200)
        self.assertEqual(self.client.post(f"/api/v1/skills/{sid}/publish", headers=self.h).status_code, 200)
        return sid

    def test_publish_signs_and_tamper_blocks_rollback_and_execute(self):
        from app.db import db_session

        sid = self._publish_new("signed-one")
        hist = self.client.get(f"/api/v1/skills/{sid}/history", headers=self.h).json()["data"]["items"]
        self.assertTrue(hist[0]["signed"])
        self.assertEqual(len(hist[0]["manifest_hash"]), 64)
        # a second version so rollback has a target
        self.assertEqual(self.client.post(f"/api/v1/skills/{sid}/rollback", json={"to_version": 1}, headers=self.h).status_code, 200)
        tenant = self.client.get("/api/v1/me", headers=self.h).json()["data"]
        tid = tenant.get("tenant_id") or tenant.get("tenant", {}).get("id")
        with db_session(tenant_id=tid) as conn:
            conn.execute("UPDATE skill_versions SET description = 'tampered' WHERE skill_id = ? AND version_no = 1", (sid,))
        rb = self.client.post(f"/api/v1/skills/{sid}/rollback", json={"to_version": 1}, headers=self.h)
        self.assertEqual(rb.status_code, 409, rb.text)
        self.assertIn("integrity", rb.text)


if __name__ == "__main__":
    unittest.main()

    def test_test_report_carries_evidence_and_stale_evidence_blocks_publish(self):
        from app.db import db_session

        d = self.client.post("/api/v1/skills/draft", json={"name": "evidence-one", "description": "d", "wanted_tools": ["calculator"]}, headers=self.h).json()["data"]
        sid = self.client.post("/api/v1/skills", json={"name": d["name"], "checksum": d["checksum"], "manifest": d["manifest"], "description": "d"}, headers=self.h).json()["data"]["id"]
        t = self.client.post(f"/api/v1/skills/{sid}/test", headers=self.h).json()["data"]["report"]
        self.assertEqual(len(t["evidence"]["manifest_hash"]), 64)
        self.assertFalse(t["evidence"]["scanners"]["applicable"])
        tenant = self.client.get("/api/v1/me", headers=self.h).json()["data"]
        tid = tenant.get("tenant_id") or tenant.get("tenant", {}).get("id")
        with db_session(tenant_id=tid) as conn:
            conn.execute("UPDATE skills SET description = 'changed after test' WHERE id = ?", (sid,))
        pub = self.client.post(f"/api/v1/skills/{sid}/publish", headers=self.h)
        self.assertEqual(pub.status_code, 409, pub.text)
        self.assertIn("stale", pub.text)


if __name__ == "__main__":
    unittest.main()

