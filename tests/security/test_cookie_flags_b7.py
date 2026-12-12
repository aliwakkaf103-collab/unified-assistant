"""B7: auth cookies carry the right flags in staging/production, and logout clears them with the same scope."""
from __future__ import annotations

import dataclasses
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
_ENV = ("DATABASE_URL", "A30_LOCKDOWN")

from fastapi.testclient import TestClient  # noqa: E402
import app.main as main_mod  # noqa: E402
import app.session_hint_mw as hint_mod  # noqa: E402
import app.auth_api as auth_mod  # noqa: E402
from app.db import init_db  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter, login_email_limiter  # noqa: E402


def _cookies(resp) -> dict[str, str]:
    out = {}
    for raw in resp.headers.get_list("set-cookie"):
        out[raw.split("=", 1)[0]] = raw.lower()
    return out


class TestCookieFlags(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved = {k: os.environ.get(k) for k in _ENV}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["A30_LOCKDOWN"] = "false"
        init_db(_DB_URL)
        cls._orig_settings = main_mod.settings
        cls._orig_hint_settings = hint_mod.settings
        cls._orig_auth_settings = auth_mod.settings

    @classmethod
    def tearDownClass(cls) -> None:
        main_mod.settings = cls._orig_settings
        hint_mod.settings = cls._orig_hint_settings
        auth_mod.settings = cls._orig_auth_settings
        for k, v in cls._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def setUp(self) -> None:
        for lim in (api_rate_limiter, auth_rate_limiter, login_email_limiter):
            lim.reset()

    def tearDown(self) -> None:
        main_mod.settings = self._orig_settings
        hint_mod.settings = self._orig_hint_settings
        auth_mod.settings = self._orig_auth_settings

    def _login(self, env: str):
        main_mod.settings = dataclasses.replace(self._orig_settings, app_env=env)
        hint_mod.settings = dataclasses.replace(self._orig_hint_settings, app_env=env)
        auth_mod.settings = dataclasses.replace(self._orig_auth_settings, app_env=env)
        client = TestClient(main_mod.app, raise_server_exceptions=False)
        return client, client.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})

    def test_production_cookies_are_secure_and_httponly_where_needed(self):
        for env in ("staging", "production"):
            _, res = self._login(env)
            self.assertEqual(res.status_code, 200, res.text)
            ck = _cookies(res)
            self.assertEqual(set(ck), {"ai_access_token", "ai_refresh_token", "ai_csrf_token", "a30_session_hint"})
            self.assertTrue(ck["a30_session_hint"].startswith("a30_session_hint=1;"))  # carries no secret
            for name in ("ai_access_token", "ai_refresh_token"):
                self.assertIn("httponly", ck[name], (env, name))
            for name, raw in ck.items():
                self.assertIn("secure", raw, (env, name))
                self.assertRegex(raw, r"samesite=(lax|strict|none)", (env, name))
            self.assertNotIn("httponly", ck["ai_csrf_token"])  # the web app must read it to echo the header
            self.assertIn("path=/api/v1/auth", ck["ai_refresh_token"])  # refresh token never rides on other routes

    def test_tokens_are_not_in_the_login_response_url_or_headers(self):
        _, res = self._login("production")
        for h in ("location", "referer", "x-access-token"):
            self.assertNotIn(h, {k.lower() for k in res.headers})

    def test_logout_clears_all_three_cookies(self):
        client, res = self._login("production")
        csrf = res.json()["data"]["csrf_token"]
        out = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
        self.assertEqual(out.status_code, 200, out.text)
        cleared = _cookies(out)
        for name in ("ai_access_token", "ai_refresh_token", "ai_csrf_token"):
            self.assertIn(name, cleared)
            self.assertRegex(cleared[name], r"max-age=0|expires=")


if __name__ == "__main__":
    unittest.main()
