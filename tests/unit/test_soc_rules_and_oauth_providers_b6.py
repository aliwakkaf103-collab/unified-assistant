"""SOC detection-rule versioning/validation/tenant scoping, incident status validation, and the OAuth provider list. None of these routes had a test."""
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


class TestSocRulesAndProviders(ApiCase):
    def _rule(self, key: str = "brute-force", **over):
        body = {"rule_key": key, "name": "Brute force login", "severity": "high", "condition_json": {"count": 5}}
        body.update(over)
        return self.req("POST", "/api/v1/soc/rules", json=body)

    def test_rule_versions_increment_per_key_and_are_listed_newest_first(self) -> None:
        v = [self._rule("vkey").json()["data"]["version"] for _ in range(3)]
        self.assertEqual(v, [1, 2, 3])
        other = self._rule("other-key")
        self.assertEqual(other.status_code, 201, other.text)
        self.assertEqual(other.json()["data"]["version"], 1)
        items = self.req("GET", "/api/v1/soc/rules").json()["data"]["items"]
        self.assertEqual(sorted(i["version"] for i in items if i["rule_key"] == "vkey"), [1, 2, 3])
        created = [i["created_at"] for i in items]
        self.assertEqual(created, sorted(created, reverse=True))
        self.assertTrue(all(i["enabled"] for i in items))

    def test_rules_are_tenant_scoped_including_versioning(self) -> None:
        self._rule("scoped")
        self.assertEqual(self.req("GET", "/api/v1/soc/rules", hdrs=self.hdrs[1]).json()["data"]["items"], [])
        r = self._rule("scoped")  # tenant A: v2
        self.assertEqual(r.json()["data"]["version"], 2)
        r = self.req("POST", "/api/v1/soc/rules", hdrs=self.hdrs[1], json={"rule_key": "scoped", "name": "B rule", "severity": "low"})
        self.assertEqual(r.json()["data"]["version"], 1)

    def test_rule_validation_errors_use_the_envelope(self) -> None:
        for over in ({"severity": "urgent"}, {"rule_key": "x"}, {"name": "x"}, {"condition_json": "not-a-dict"}):
            r = self._rule(**over)
            self.assertEqual(r.status_code, 422, f"{over}: {r.text}")
            self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")
            self.assertIn("request_id", r.json()["meta"])

    def test_soc_routes_require_authentication(self) -> None:
        c = TestClient(app, raise_server_exceptions=False)
        self.assertEqual(c.get("/api/v1/soc/rules").status_code, 401)
        self.assertEqual(c.post("/api/v1/soc/rules", json={"rule_key": "ab", "name": "ab", "severity": "low"}).status_code, 401)

    def test_incident_status_validation_and_not_found(self) -> None:
        iid = str(uuid4())
        r = self.req("PATCH", f"/api/v1/soc/incidents/{iid}/status", json={"status": "closed"})
        self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(r.json()["error"]["code"], "NOT_FOUND")
        r = self.req("PATCH", f"/api/v1/soc/incidents/{iid}/status", json={"status": "exploded"})
        self.assertEqual(r.status_code, 422, r.text)
        self.assertEqual(self.req("PATCH", "/api/v1/soc/incidents/nope/status", json={"status": "closed"}).status_code, 400)

    def test_oauth_providers_list_matches_registry_and_is_sorted(self) -> None:
        from providers.oauth import OAUTH_PROVIDERS

        r = self.req("GET", "/api/v1/integrations/providers")
        self.assertEqual(r.status_code, 200, r.text)
        items = r.json()["data"]["items"]
        self.assertEqual({i["provider"] for i in items}, set(OAUTH_PROVIDERS))
        for i in items:
            self.assertEqual(i["allowed_scopes"], sorted(i["allowed_scopes"]))
            self.assertTrue(i["display_name"])
            self.assertNotIn("client_secret", i)
        self.assertEqual(TestClient(app, raise_server_exceptions=False).get("/api/v1/integrations/providers").status_code, 401)


if __name__ == "__main__":
    unittest.main()
