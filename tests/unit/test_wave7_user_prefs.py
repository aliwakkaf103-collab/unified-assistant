"""W29 + P14: server-persisted language/theme + persona tone per user.

Round-trips through user_settings (migration 0034): language/theme follow the
account instead of localStorage, persona tone slider persists 0-100. Unknown
keys and out-of-range values are rejected; users cannot see each other's prefs.
"""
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
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402


def _mk_user(client: TestClient, slug: str) -> dict:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"{slug}@example.test", "password": "Strong-W7-Password-2026!", "display_name": slug, "tenant_name": "W7 WS", "tenant_slug": slug},
    )
    assert reg.status_code == 201, reg.text
    login = client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-W7-Password-2026!"})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


class TestUserPrefs(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        cls.a_headers = _mk_user(cls.client, "w7-pref-a")
        cls.b_headers = _mk_user(cls.client, "w7-pref-b")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_roundtrip_lang_theme_tone(self) -> None:
        for key, value in (("pref_lang", "en"), ("pref_theme", "day"), ("persona_tone", "65")):
            res = self.client.put("/api/v1/users/me/preferences", json={"key": key, "value": value}, headers=self.a_headers)
            self.assertEqual(res.status_code, 200, res.text)
        got = self.client.get("/api/v1/users/me/preferences", headers=self.a_headers)
        self.assertEqual(got.status_code, 200, got.text)
        data = got.json()["data"]
        self.assertEqual(data["pref_lang"], "en")
        self.assertEqual(data["pref_theme"], "day")
        self.assertEqual(data["persona_tone"], 65)

    def test_update_overwrites(self) -> None:
        self.client.put("/api/v1/users/me/preferences", json={"key": "pref_lang", "value": "en"}, headers=self.a_headers)
        self.client.put("/api/v1/users/me/preferences", json={"key": "pref_lang", "value": "ar"}, headers=self.a_headers)
        got = self.client.get("/api/v1/users/me/preferences", headers=self.a_headers)
        self.assertEqual(got.json()["data"]["pref_lang"], "ar")

    def test_validation(self) -> None:
        unknown = self.client.put("/api/v1/users/me/preferences", json={"key": "theme_color", "value": "blue"}, headers=self.a_headers)
        self.assertEqual(unknown.status_code, 400, unknown.text)
        bad_lang = self.client.put("/api/v1/users/me/preferences", json={"key": "pref_lang", "value": "fr"}, headers=self.a_headers)
        self.assertEqual(bad_lang.status_code, 400, bad_lang.text)
        bad_tone = self.client.put("/api/v1/users/me/preferences", json={"key": "persona_tone", "value": "150"}, headers=self.a_headers)
        self.assertEqual(bad_tone.status_code, 400, bad_tone.text)
        nonnum = self.client.put("/api/v1/users/me/preferences", json={"key": "persona_tone", "value": "loud"}, headers=self.a_headers)
        self.assertEqual(nonnum.status_code, 400, nonnum.text)

    def test_users_are_isolated(self) -> None:
        self.client.put("/api/v1/users/me/preferences", json={"key": "pref_theme", "value": "night"}, headers=self.a_headers)
        got_b = self.client.get("/api/v1/users/me/preferences", headers=self.b_headers)
        self.assertIsNone(got_b.json()["data"]["pref_theme"])

    def test_unauthenticated_rejected(self) -> None:
        res = TestClient(app).get("/api/v1/users/me/preferences")
        self.assertEqual(res.status_code, 401, res.text)


if __name__ == "__main__":
    unittest.main()
