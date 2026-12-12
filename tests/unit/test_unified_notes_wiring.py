"""Unified notes: add/list/edit/delete/clear through the shared HTTP stack. Synthetic; no model."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers", "packages/persona", "packages/helpers", "packages/jobs"):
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


class TestUnifiedNotes(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "unify-notes"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": f"{slug}@example.test", "password": "Xq9#mZ2vL8pWfT4!", "display_name": "N", "tenant_name": "N WS", "tenant_slug": slug},
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Xq9#mZ2vL8pWfT4!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _post(self, text: str) -> str:
        c = self.client
        projects = c.get("/api/v1/projects", headers=self.headers).json()["data"]["items"]
        conv = c.post("/api/v1/conversations", json={"project_id": projects[0]["id"], "title": "t"}, headers=self.headers)
        self.assertEqual(conv.status_code, 201, conv.text)
        posted = c.post(f"/api/v1/conversations/{conv.json()['data']['id']}/messages", json={"content": text}, headers=self.headers)
        self.assertEqual(posted.status_code, 202, posted.text)
        return posted.json()["data"]["reply_content"]

    def test_notes_flow(self) -> None:
        self.assertIn("رقم 1", self._post("سجل ملاحظة: اشتري حليب"))
        self.assertIn("رقم 2", self._post("ملاحظة: اتصل بسامر"))
        listed = self._post("شو ملاحظاتي")
        self.assertIn("اشتري حليب", listed)
        self.assertIn("اتصل بسامر", listed)
        self.assertIn("عدلت ملاحظة 1", self._post("عدل ملاحظة 1: اشتري حليب وخبز"))
        self.assertIn("حليب وخبز", self._post("ملاحظاتي"))
        self.assertIn("حذفت ملاحظة 2", self._post("احذف ملاحظة 2"))
        self.assertIn("ما في", self._post("احذف ملاحظة 9"))
        ask = self._post("امسح كل ملاحظاتي")
        self.assertIn("أكد", ask)
        done = self._post("أكد حذف ملاحظاتي")
        self.assertIn("حذفت كل", done)


if __name__ == "__main__":
    unittest.main()
