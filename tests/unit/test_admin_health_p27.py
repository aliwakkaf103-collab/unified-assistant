"""P27: owner-only /admin/health carries worker heartbeat age and llm key presence (never the key) for the admin page."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

F = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
F.close()
URL_ = f"sqlite:///{F.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402

PW = "Strong-P27-Password-2026!"
OWNER, OTHER = "owner27@example.test", "other27@example.test"


class TestAdminHealth(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = {k: os.environ.get(k) for k in ("DATABASE_URL", "A30_LOCKDOWN_ALLOWED_EMAILS", "OPENAI_API_KEY", "GEMINI_API_KEY")}
        os.environ["DATABASE_URL"] = URL_
        os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = OWNER
        os.environ["GEMINI_API_KEY"] = "sk-secret-do-not-leak-27"
        os.environ.pop("OPENAI_API_KEY", None)
        init_db(URL_)
        auth_rate_limiter.reset()
        cls.c = TestClient(app, raise_server_exceptions=False)
        cls.tok = {}
        for i, e in enumerate((OWNER, OTHER)):
            assert cls.c.post("/api/v1/auth/register", json={"email": e, "password": PW, "display_name": "T", "tenant_name": "T WS", "tenant_slug": f"p27-{i}"}).status_code == 201
            r = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": e, "password": PW})
            cls.tok[e] = {"Authorization": f"Bearer {r.json()['data']['access_token']}"}
        me = cls.c.get("/api/v1/me", headers=cls.tok[OWNER]).json()["data"]
        with db_session(tenant_id=me["active_tenant_id"]) as conn:  # RLS on PG needs tenant context
            conn.set_user_context(me["user"]["id"])
            conn.execute("UPDATE users SET access_tier = 'super_admin' WHERE email = ?", (OWNER,))

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        for k, v in cls._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(F.name):
            os.remove(F.name)

    def _get(self, who):
        return TestClient(app, raise_server_exceptions=False).get("/api/v1/admin/health", headers=self.tok[who])

    def test_non_owner_is_forbidden(self) -> None:
        self.assertEqual(self._get(OTHER).status_code, 403)
        self.assertEqual(TestClient(app, raise_server_exceptions=False).get("/api/v1/admin/health").status_code, 401)

    def test_owner_gets_heartbeat_llm_and_timestamp(self) -> None:
        with mock.patch("app.admin_api.worker_heartbeat_age_seconds", return_value=42):
            r = self._get(OWNER)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual(d["worker_heartbeat_age_seconds"], 42)
        self.assertIs(d["llm_key_present"], True)
        self.assertTrue(d["generated_at"])
        self.assertNotIn("sk-secret-do-not-leak-27", r.text)

    def test_redis_failure_does_not_break_the_page(self) -> None:
        with mock.patch("app.admin_api.worker_heartbeat_age_seconds", side_effect=RuntimeError("redis down")):
            r = self._get(OWNER)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIsNone(r.json()["data"]["worker_heartbeat_age_seconds"])

    def test_no_heartbeat_is_null(self) -> None:
        with mock.patch("app.admin_api.worker_heartbeat_age_seconds", return_value=None):
            self.assertIsNone(self._get(OWNER).json()["data"]["worker_heartbeat_age_seconds"])


if __name__ == "__main__":
    unittest.main()
