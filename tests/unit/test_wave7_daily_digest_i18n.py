"""P03 digest i18n: the digest copy follows the user's server-persisted
pref_lang (W29). English stays byte-identical to the pre-i18n strings; Arabic
uses the placeholder Levantine wording pending Ali's review.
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
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-W7-Password-2026!"


def _register(client: TestClient, slug: str) -> dict:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"{slug}@example.test", "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": slug},
    )
    assert reg.status_code == 201, reg.text
    login = client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


class TestDailyDigestI18n(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_arabic_pref_gets_arabic_digest(self) -> None:
        headers = _register(self.client, "w7-i18n-ar")
        put = self.client.put("/api/v1/users/me/preferences", json={"key": "pref_lang", "value": "ar"}, headers=headers)
        self.assertEqual(put.status_code, 200, put.text)
        res = self.client.post("/api/v1/digest/daily", headers=headers)
        self.assertEqual(res.status_code, 201, res.text)
        data = res.json()["data"]
        self.assertTrue(data["created"])
        self.assertEqual(data["notification"]["title"], "ملخص اليوم")
        self.assertIn("مهمة", data["notification"]["body"])
        self.assertIn("بانتظارك", data["notification"]["body"])

    def test_default_and_explicit_en_stay_english(self) -> None:
        # Unset pref: English default, byte-identical to the pre-i18n strings.
        headers = _register(self.client, "w7-i18n-default")
        res = self.client.post("/api/v1/digest/daily", headers=headers)
        self.assertEqual(res.status_code, 201, res.text)
        data = res.json()["data"]
        self.assertEqual(data["notification"]["title"], "Daily digest")
        self.assertEqual(data["notification"]["body"], "0 tasks completed today, 0 approvals pending.")

        # Explicit en pref: identical output.
        headers_en = _register(self.client, "w7-i18n-en")
        put = self.client.put("/api/v1/users/me/preferences", json={"key": "pref_lang", "value": "en"}, headers=headers_en)
        self.assertEqual(put.status_code, 200, put.text)
        res_en = self.client.post("/api/v1/digest/daily", headers=headers_en)
        self.assertEqual(res_en.status_code, 201, res_en.text)
        data_en = res_en.json()["data"]
        self.assertEqual(data_en["notification"]["title"], "Daily digest")
        self.assertEqual(data_en["notification"]["body"], "0 tasks completed today, 0 approvals pending.")


if __name__ == "__main__":
    unittest.main()
