"""P01: GET /conversations/{id}/export (md|json), tenant isolation, format validation, cap."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db, db_session  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402

PW = "Strong-Chat-Password-2026!"


def _signup(client, slug):
    r = client.post("/api/v1/auth/register", json={"email": f"{slug}@example.test", "password": PW, "display_name": slug, "tenant_name": slug, "tenant_slug": slug})
    assert r.status_code == 201, r.text
    l = client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": PW})
    assert l.status_code == 200, l.text
    return {"Authorization": f"Bearer {l.json()['data']['access_token']}"}, l.json()["data"]


class TestConversationExportP01(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        cls.h, _ = _signup(cls.client, "exp-p01-a")
        cls.hb, _ = _signup(cls.client, "exp-p01-b")
        pid = cls.client.get("/api/v1/projects", headers=cls.h).json()["data"]["items"][0]["id"]
        cls.cid = cls.client.post("/api/v1/conversations", json={"project_id": pid, "title": "Plan"}, headers=cls.h).json()["data"]["id"]
        cls.tenant = cls.client.get("/api/v1/conversations", headers=cls.h).json()
        with db_session() as conn:
            row = conn.execute("SELECT tenant_id FROM conversations WHERE id = ?", (cls.cid,)).fetchone()
            cls.tenant_id = row["tenant_id"]
            for i in range(1, 4):
                conn.execute(
                    "INSERT INTO messages (id, tenant_id, conversation_id, sequence_no, sender_type, content, attachments, created_at) VALUES (?,?,?,?,?,?,?,?)",
                    (f"00000000-0000-4000-8000-00000000000{i}", cls.tenant_id, cls.cid, i, "user" if i % 2 else "agent", f"msg {i} مرحبا", "[]", f"2026-01-0{i}T00:00:00+00:00"),
                )

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old is not None:
            os.environ["DATABASE_URL"] = cls._old
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_markdown_default(self):
        r = self.client.get(f"/api/v1/conversations/{self.cid}/export", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("text/markdown", r.headers["content-type"])
        self.assertIn("attachment", r.headers["content-disposition"])
        self.assertIn("# Plan", r.text)
        self.assertIn("msg 2 مرحبا", r.text)

    def test_json(self):
        r = self.client.get(f"/api/v1/conversations/{self.cid}/export?format=json", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = json.loads(r.text)
        self.assertEqual(body["message_count"], 3)
        self.assertFalse(body["truncated"])
        self.assertEqual([m["sequence_no"] for m in body["messages"]], [1, 2, 3])

    def test_bad_format(self):
        r = self.client.get(f"/api/v1/conversations/{self.cid}/export?format=pdf", headers=self.h)
        self.assertEqual(r.status_code, 400)

    def test_other_tenant_404_and_bad_id(self):
        self.assertEqual(self.client.get(f"/api/v1/conversations/{self.cid}/export", headers=self.hb).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/conversations/not-a-uuid/export", headers=self.h).status_code, 400)

    def test_unauthenticated(self):
        self.assertIn(TestClient(app).get(f"/api/v1/conversations/{self.cid}/export").status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()


class TestExportWebWiringP01(unittest.TestCase):
    def test_button_and_strings(self):
        src = (ROOT_DIR / "apps/web/src/screens/ConversationsScreen.tsx").read_text(encoding="utf-8")
        tr = (ROOT_DIR / "apps/web/src/i18n/translations.ts").read_text(encoding="utf-8")
        self.assertIn("/export?format=", src)
        self.assertEqual(tr.count("exportConvMd:"), 2)
        self.assertEqual(tr.count("exportFailed:"), 2)
