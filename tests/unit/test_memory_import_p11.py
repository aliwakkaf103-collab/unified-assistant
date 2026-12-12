"""P11: Markdown memory import - parsing, noise filtering, bounds, candidate status."""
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
from app.memory_import import MAX_ITEMS, parse_markdown_items  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sessions_common import PW, login, register  # noqa: E402


class TestMarkdownParsing(unittest.TestCase):
    def test_bullets_under_headings(self) -> None:
        md = "# Preferences\n- Ali drinks mateh in the morning\n* Prefers concise replies\n\n## Work\n- Review board deck on Thursday nights"
        items = parse_markdown_items(md)
        self.assertEqual(len(items), 3)
        self.assertEqual(items[0]["subject"], "Preferences")
        self.assertEqual(items[2]["subject"], "Work")

    def test_noise_is_dropped(self) -> None:
        md = "# Notes\n```\n- code line stays out\n```\n- ok\n- ![img](http://x/y.png)\n- https://example.com/only-a-link\n- [link text](https://example.com) keeps its text\n- \nParagraph without bullet marker\n"
        items = parse_markdown_items(md)
        contents = [i["content"] for i in items]
        self.assertNotIn("code line stays out", contents)
        self.assertNotIn("ok", contents)  # below MIN_CONTENT_CHARS
        self.assertFalse(any(c.startswith("http") for c in contents))
        self.assertIn("link text keeps its text", contents)
        self.assertFalse(any("Paragraph" in c for c in contents))

    def test_item_cap(self) -> None:
        md = "\n".join(f"- item number {i} with enough text" for i in range(MAX_ITEMS + 20))
        self.assertEqual(len(parse_markdown_items(md)), MAX_ITEMS)


class TestImportEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        register(cls.client, "p11imp")
        cls.sess = login(app, "p11imp@example.test")
        me = cls.client.get("/api/v1/me", headers=cls.sess["h"]).json()["data"]
        cls.tid = me["active_tenant_id"]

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

    def test_import_creates_candidates_not_active(self) -> None:
        r = self.client.post(
            "/api/v1/memory/import",
            headers=self.sess["h"],
            json={"markdown": "# Facts\n- Ali takes coffee without sugar\n- The shop opens at nine"},
        )
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["data"]["imported"], 2)
        with db_session() as conn:
            conn.set_tenant_context(self.tid)
            rows = conn.execute(
                "SELECT status, source, subject FROM memory_items WHERE tenant_id = ? AND source = 'markdown_import'",
                (self.tid,),
            ).fetchall()
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["status"] == "candidate" for r in rows))
        self.assertTrue(all(r["subject"] == "Facts" for r in rows))

    def test_empty_parse_still_201_with_zero(self) -> None:
        r = self.client.post("/api/v1/memory/import", headers=self.sess["h"], json={"markdown": "no bullets here"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["data"]["imported"], 0)

    def test_secret_looking_bullets_are_dropped(self) -> None:
        key = "ghp_" + "a1" * 20
        r = self.client.post(
            "/api/v1/memory/import",
            headers=self.sess["h"],
            json={"markdown": "# Notes\n- Ali takes coffee without sugar\n- my token is " + key + " keep it safe"},
        )
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["data"]["imported"], 1)
        self.assertEqual(r.json()["data"]["skipped_secrets"], 1)
        with db_session() as conn:
            conn.set_tenant_context(self.tid)
            n = conn.execute(
                "SELECT COUNT(*) AS n FROM memory_items WHERE tenant_id = ? AND source = 'markdown_import' AND content LIKE ?",
                (self.tid, "%ghp_%"),
            ).fetchone()["n"]
        self.assertEqual(int(n), 0)

    def test_oversize_body_rejected(self) -> None:
        r = self.client.post("/api/v1/memory/import", headers=self.sess["h"], json={"markdown": "x" * 10001})
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
