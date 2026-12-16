"""POST /skills/{id}/activate must not resurrect a rejected (failed static security check) or disabled skill: it used to set approved, and approved skills are executable."""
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


def _manifest(name: str) -> dict:
    return {
        "skill_id": str(uuid4()),
        "name": name,
        "version": "1.0.0",
        "description": "lifecycle probe",
        "inputs": {"type": "object"},
        "outputs": {"type": "object"},
        "permissions": ["communication:write"],
        "allowed_tools": ["external_notify"],
        "model_policy": {"tier": "economy"},
        "budget_limits": {"max_cost_usd": 0.25},
        "timeout": 15,
        "execution_policy": {
            "egress_allowlist": [],
            "max_memory_mb": 128,
            "max_cpu": 0.5,
            "steps": [{"tool": "external_notify", "payload": {"recipient": "x@y.z", "message": "hi"}}],
        },
    }


class SkillCase(ApiCase):
    def _create(self, name: str | None = None, manifest: dict | None = None, hdrs=None) -> str:
        name = name or f"sk-{uuid4().hex[:8]}"
        r = self.req("POST", "/api/v1/skills", hdrs=hdrs, json={"name": name, "version": "1.0.0", "description": "d", "manifest": manifest if manifest is not None else _manifest(name), "checksum": "1234567890ab"})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def _status(self, sid: str) -> str:
        return self.req("GET", f"/api/v1/skills/{sid}").json()["data"]["approval_status"]


class TestSkillActivateGuard(SkillCase):
    def test_rejected_skill_cannot_be_activated_or_executed(self) -> None:
        sid = self._create(manifest={})
        self.assertEqual(self.req("POST", f"/api/v1/skills/{sid}/test").status_code, 400)
        r = self.req("POST", f"/api/v1/skills/{sid}/activate")
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(r.json()["error"]["code"], "CONFLICT")
        self.assertEqual(self._status(sid), "rejected")
        self.assertEqual(self.req("POST", f"/api/v1/skills/{sid}/execute", json={"inputs": {}}).status_code, 403)

    def test_disabled_skill_cannot_be_activated(self) -> None:
        sid = self._create()
        self.req("DELETE", f"/api/v1/skills/{sid}")
        self.assertEqual(self.req("POST", f"/api/v1/skills/{sid}/activate").status_code, 409)
        self.assertEqual(self._status(sid), "disabled")

    def test_draft_and_tested_skills_can_still_be_activated(self) -> None:
        draft = self._create()
        r = self.req("POST", f"/api/v1/skills/{draft}/activate")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self._status(draft), "approved")
        tested = self._create()
        self.req("POST", f"/api/v1/skills/{tested}/test")
        self.assertEqual(self.req("POST", f"/api/v1/skills/{tested}/activate").status_code, 200)

    def test_edit_back_to_draft_allows_reactivation(self) -> None:
        sid = self._create()
        self.req("DELETE", f"/api/v1/skills/{sid}")
        self.assertEqual(self.req("PATCH", f"/api/v1/skills/{sid}", json={"approval_status": "draft"}).status_code, 200)
        self.assertEqual(self.req("POST", f"/api/v1/skills/{sid}/activate").status_code, 200)


if __name__ == "__main__":
    unittest.main()
