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
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"
os.environ["A30_LOCKDOWN"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
# Public (pre-session) mutating routes: no cookie session exists yet, so CSRF cannot apply.
# Keep in sync with PUBLIC_MUTATING in test_csrf_route_coverage_i01.py.
# refresh/logout are public but cookie-driven, and are exercised separately below.
PUBLIC = {
    "/api/v1/auth/register/code", "/api/v1/auth/register", "/api/v1/auth/session",
    "/api/v1/auth/email-code/request", "/api/v1/auth/email-code/verify",
    "/api/v1/auth/google/exchange", "/api/v1/auth/google/callback",
    "/api/v1/auth/refresh", "/api/v1/auth/logout",
    "/api/v1/auth/password-reset/request", "/api/v1/auth/password-reset/confirm",
    # Credential-in-body/header routes (pairing code, device token, backup bearer token), no cookie session.
    "/api/v1/devices/pair", "/api/v1/channels/telegram/webhook/{tenant_slug}", "/api/v1/device/commands/{command_id}/result", "/api/v1/ops/backup-report",
}


def _pairs():
    for route in app.routes:
        methods = getattr(route, "methods", None)
        if methods and route.path not in PUBLIC:
            for m in sorted(methods & MUTATING):
                yield m, route.path


class TestCsrfBehaviorS09(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _login(self):
        c = TestClient(app)
        res = c.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        self.assertEqual(res.status_code, 200)
        return c, res.json()["data"]["csrf_token"]

    def test_every_cookie_authenticated_mutating_route_rejects_missing_or_wrong_csrf(self):
        c, csrf = self._login()
        pairs = list(_pairs())
        self.assertGreater(len(pairs), 30)
        bad = []
        for method, path in pairs:
            url = re.sub(r"\{[^}]+\}", "x", path)
            for headers in ({}, {"X-CSRF-Token": csrf + "tampered"}):
                r = c.request(method, url, json={}, headers=headers)
                try:
                    code = r.json().get("error", {}).get("code")
                except Exception:
                    code = None
                if r.status_code != 403 or code != "CSRF_FAILED":
                    bad.append((method, path, bool(headers), r.status_code, code))
        self.assertEqual(bad, [], "mutating routes that accept a cookie session without a valid CSRF token")

    def test_refresh_and_logout_with_cookies_require_csrf(self):
        c, csrf = self._login()
        for path in ("/api/v1/auth/refresh", "/api/v1/auth/logout"):
            r = c.post(path)
            self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "CSRF_FAILED"), path)

    def test_valid_csrf_passes_the_guard(self):
        c, csrf = self._login()
        r = c.post("/api/v1/projects", json={"key": "s09-ok", "name": "ok", "description": ""}, headers={"X-CSRF-Token": csrf})
        self.assertEqual(r.status_code, 201)

    def test_bearer_callers_are_not_subject_to_csrf(self):
        c, csrf = self._login()
        token = c.cookies.get("ai_access_token")
        anon = TestClient(app)
        r = anon.post("/api/v1/projects", json={"key": "s09-bearer", "name": "b", "description": ""}, headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(r.status_code, 201)


if __name__ == "__main__":
    unittest.main()
