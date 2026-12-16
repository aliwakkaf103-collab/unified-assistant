"""B7 security sweeps over EVERY registered route (all methods, not only mutating ones).

1. Unauthenticated sweep: every route must answer 401/403 unless it is on an explicit, reviewed
   public allowlist. A new public route has to be added here on purpose.
2. Garbage-credential sweep: a malformed Bearer token never yields 2xx/5xx on protected routes.
3. Input-validation sweep: with a valid session, hostile path parameters (non-UUID, SQL-looking,
   NUL byte, 400-digit number) and a wrong-shaped JSON body never produce a 5xx or an unhandled
   exception on any route. 501 is allowed only for the optional Google OAuth start route.
"""
from __future__ import annotations

import os
import re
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
_ENV = ("DATABASE_URL", "APP_ENV", "A30_LOCKDOWN")

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

# (method, path) pairs reachable without a session by design.
PUBLIC = {
    ("GET", "/api/v1/openapi.json"),
    ("GET", "/api/v1/docs"),
    ("GET", "/docs/oauth2-redirect"),
    ("GET", "/redoc"),
    ("GET", "/api/v1/auth/session-state"),
    ("GET", "/api/v1/analytics/config"),
    ("GET", "/api/v1/health/live"),
    ("GET", "/api/v1/livez"),
    ("GET", "/api/v1/health/ready"),
    ("GET", "/api/v1/readyz"),
    ("GET", "/api/v1/public/status"),
    ("GET", "/api/v1/metrics/prometheus"),  # counters only, no labels with user data
    ("GET", "/api/v1/auth/google/start"),
    ("GET", "/api/v1/auth/google/callback"),
    ("GET", "/api/v1/integrations/google/callback"),  # validates its own signed state
    ("POST", "/api/v1/auth/register/code"),
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/session"),
    ("POST", "/api/v1/auth/email-code/request"),
    ("POST", "/api/v1/auth/email-code/verify"),
    ("POST", "/api/v1/auth/google/exchange"),
    ("POST", "/api/v1/auth/google/callback"),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/logout"),
    ("POST", "/api/v1/auth/password-reset/request"),
    ("POST", "/api/v1/auth/password-reset/confirm"),
    ("POST", "/api/v1/devices/pair"),  # one-time pairing code is the credential
    ("POST", "/api/v1/channels/telegram/webhook/{tenant_slug}"),  # secret header is the credential
    ("POST", "/api/v1/ops/backup-report"),  # own bearer token, off by default
}
SKIP_METHODS = {"HEAD", "OPTIONS"}


def _routes():
    for route in app.routes:
        methods = getattr(route, "methods", None)
        if not methods:
            continue
        for m in sorted(methods - SKIP_METHODS):
            yield m, route.path


def _fill(path: str, value: str) -> str:
    return re.sub(r"\{[^}]+\}", value.replace("/", "_"), path)


class TestRouteSweeps(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved = {k: os.environ.get(k) for k in _ENV}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["APP_ENV"] = "development"
        os.environ["A30_LOCKDOWN"] = "false"
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        pw = "Strong-Orchid-Matrix-2026!"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": "sweep@example.test", "password": pw, "display_name": "Sweep", "tenant_name": "Sweep WS", "tenant_slug": "sweep-ws"},
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": "sweep@example.test", "password": pw})
        assert login.status_code == 200, login.text
        cls.auth = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        for k, v in cls._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _call(self, method, path, headers=None):
        api_rate_limiter.reset()
        auth_rate_limiter.reset()
        # Fresh client: the login above leaves a session cookie on cls.client.
        with TestClient(app, raise_server_exceptions=False) as anon:
            return anon.request(method, path, json=None if method == "GET" else {}, headers=headers or {})

    def test_allowlist_has_no_stale_entries(self):
        existing = set(_routes())
        # Interactive docs/schema routes are not mounted in production (APP_ENV=production).
        docs = {("GET", "/api/v1/openapi.json"), ("GET", "/api/v1/docs"), ("GET", "/docs/oauth2-redirect"), ("GET", "/redoc")}
        self.assertEqual(PUBLIC - existing - docs, set(), "public allowlist entry for a route that no longer exists")

    def test_every_non_public_route_rejects_anonymous(self):
        leaks = []
        for method, path in _routes():
            if (method, path) in PUBLIC:
                continue
            status = self._call(method, _fill(path, "00000000-0000-0000-0000-000000000000")).status_code
            if status not in (401, 403):
                leaks.append((status, method, path))
        self.assertEqual(leaks, [], "route answered an anonymous request with something other than 401/403")

    def test_garbage_bearer_never_succeeds_or_crashes(self):
        bad = []
        for token in ("garbage", "a.b.c", "Bearer", "x" * 5000):
            for method, path in _routes():
                if (method, path) in PUBLIC:
                    continue
                status = self._call(method, _fill(path, "1"), {"Authorization": f"Bearer {token}"}).status_code
                if status not in (401, 403):
                    bad.append((status, method, path, token[:6]))
        self.assertEqual(bad, [])

    def test_hostile_inputs_never_cause_5xx(self):
        crashes = []
        for method, path in _routes():
            for value in ("not-a-uuid", "'; DROP TABLE users;--", "%00", "9" * 400):
                api_rate_limiter.reset()
                auth_rate_limiter.reset()
                status = self.client.request(
                    method, _fill(path, value), json=None if method == "GET" else {"x": [1], "name": 5}, headers=self.auth
                ).status_code
                if status >= 500 and (method, path) != ("GET", "/api/v1/auth/google/start"):
                    crashes.append((status, method, path, value[:10]))
        self.assertEqual(crashes, [])


if __name__ == "__main__":
    unittest.main()
