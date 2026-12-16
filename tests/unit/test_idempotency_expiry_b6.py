"""Idempotency records live 24h. Expired records used to replay (or 409) forever because the lookup ignored expires_at. Also covers live-record replay, payload conflict, and tenant scoping of keys."""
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
from uuid import uuid4  # noqa: E402


class TestIdempotencyExpiry(ApiCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.project_id = cls.req(cls, "POST", "/api/v1/projects", json={"key": "idem", "name": "I"}).json()["data"]["id"]
        cls.tid = cls.req(cls, "GET", "/api/v1/me").json()["data"]["active_tenant_id"]

    def _post(self, key: str, title: str = "t", hdrs=None):
        h = {**(hdrs or self.a), "Idempotency-Key": key}
        pid = self.project_id if hdrs is None else self.req("POST", "/api/v1/projects", hdrs=hdrs, json={"key": f"p{uuid4().hex[:6]}", "name": "x"}).json()["data"]["id"]
        return self.req("POST", "/api/v1/tasks", hdrs=h, json={"project_id": pid, "title": title})

    def test_live_record_replays_same_payload_and_conflicts_on_different(self) -> None:
        key = f"live-{uuid4().hex}"
        first = self._post(key)
        again = self._post(key)
        self.assertEqual((first.status_code, again.status_code), (202, 202))
        self.assertEqual(first.json()["data"]["id"], again.json()["data"]["id"])
        diff = self._post(key, title="other")
        self.assertEqual(diff.status_code, 409, diff.text)
        self.assertEqual(diff.json()["error"]["code"], "CONFLICT")

    def test_expired_record_is_ignored_so_key_can_be_reused(self) -> None:
        key = f"old-{uuid4().hex}"
        first = self._post(key)
        self.assertEqual(first.status_code, 202, first.text)
        with db_session(tenant_id=self.tid) as conn:
            conn.execute("UPDATE idempotency_records SET expires_at = '2000-01-01T00:00:00Z' WHERE idempotency_key = ?", (key,))
        fresh = self._post(key, title="a different request after expiry")
        self.assertEqual(fresh.status_code, 202, fresh.text)
        self.assertNotEqual(fresh.json()["data"]["id"], first.json()["data"]["id"])
        # and the new record now replays normally
        again = self._post(key, title="a different request after expiry")
        self.assertEqual(again.json()["data"]["id"], fresh.json()["data"]["id"])

    def test_same_key_in_two_tenants_is_independent(self) -> None:
        key = f"shared-{uuid4().hex}"
        a = self._post(key)
        b = self._post(key, hdrs=self.hdrs[1])
        self.assertEqual((a.status_code, b.status_code), (202, 202))
        self.assertNotEqual(a.json()["data"]["id"], b.json()["data"]["id"])

    def test_key_longer_than_200_chars_rejected(self) -> None:
        self.assertEqual(self._post("k" * 201).status_code, 422)


if __name__ == "__main__":
    unittest.main()
