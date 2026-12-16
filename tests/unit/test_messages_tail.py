"""Skill foundry op 5: draft a skill from a conversation (never saved, never published)."""
from __future__ import annotations

import copy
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
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from unittest import mock  # noqa: E402
from app import skill_foundry_api as sfa  # noqa: E402

_PW = "Strong-Versions-Password-2026!"




class _Resp:
    def __init__(self, content):
        self.content = content


class _FakeRouter:
    providers = {"mock": object()}

    def __init__(self, content=None, boom=False):
        self.calls = 0
        self.content = content
        self.boom = boom

    def generate_with_fallback(self, **kwargs):
        self.calls += 1
        if self.boom:
            raise RuntimeError("down")
        return _Resp(self.content), None, None


class TestMessagesTail(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.h = cls._register("mt1")
        cls.h2 = cls._register("mt2")

    @classmethod
    def _register(cls, slug):
        email = f"{slug}@example.test"
        r = cls.client.post("/api/v1/auth/register", json={"email": email, "password": _PW, "display_name": slug, "tenant_name": slug, "tenant_slug": f"{slug}-ws"})
        assert r.status_code == 201, r.text
        l = cls.client.post("/api/v1/auth/session", json={"email": email, "password": _PW})
        assert l.status_code == 200, l.text
        return {"Authorization": f"Bearer {l.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _conv(self, headers, title="Weekly Summary", n=2):
        projects = self.client.get("/api/v1/projects", headers=headers).json()["data"]["items"]
        pid = projects[0]["id"] if projects else self.client.post("/api/v1/projects", json={"name": "p"}, headers=headers).json()["data"]["id"]
        c = self.client.post("/api/v1/conversations", json={"project_id": pid, "title": title}, headers=headers)
        self.assertEqual(c.status_code, 201, c.text)
        cid = c.json()["data"]["id"]
        if n:
            from app.db import db_session, utc_now
            from uuid import uuid4
            tid = self.client.get("/api/v1/me", headers=headers).json()["data"]["active_tenant_id"]
            with db_session(tenant_id=tid) as conn:
                for i in range(n):
                    conn.execute(
                        "INSERT INTO messages (id, tenant_id, conversation_id, sequence_no, sender_type, sender_id, content, attachments, created_at) VALUES (?, ?, ?, ?, ?, NULL, ?, '[]', ?)",
                        (str(uuid4()), tid, cid, i + 1, "user" if i % 2 == 0 else "agent", f"message {i} about weekly summary", utc_now()),
                    )
        return cid

    def _skills(self):
        return self.client.get("/api/v1/skills", headers=self.h).json()["data"]["items"]

    def _post(self, cid, headers=None):
        return self.client.post("/api/v1/skills/from-conversation", json={"conversation_id": cid}, headers=self.h if headers is None else headers)

    def test_tail_returns_newest_page_and_pages_back(self):
        cid = self._conv(self.h, n=12)
        r = self.client.get(f"/api/v1/conversations/{cid}/messages?limit=5&tail=true", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual([m["sequence_no"] for m in d["items"]], [8, 9, 10, 11, 12])
        self.assertEqual(d["prev_cursor"], "8")
        r2 = self.client.get(f"/api/v1/conversations/{cid}/messages?limit=5&tail=true&before=8", headers=self.h).json()["data"]
        self.assertEqual([m["sequence_no"] for m in r2["items"]], [3, 4, 5, 6, 7])
        r3 = self.client.get(f"/api/v1/conversations/{cid}/messages?limit=5&tail=true&before=3", headers=self.h).json()["data"]
        self.assertEqual([m["sequence_no"] for m in r3["items"]], [1, 2])
        self.assertIsNone(r3["prev_cursor"])

    def test_tail_short_chat_has_no_prev_cursor_and_isolated(self):
        cid = self._conv(self.h, n=3)
        d = self.client.get(f"/api/v1/conversations/{cid}/messages?tail=true", headers=self.h).json()["data"]
        self.assertEqual(len(d["items"]), 3)
        self.assertIsNone(d["prev_cursor"])
        self.assertEqual(self.client.get(f"/api/v1/conversations/{cid}/messages?tail=true", headers=self.h2).status_code, 404)

    def test_forward_paging_unchanged(self):
        cid = self._conv(self.h, n=4)
        d = self.client.get(f"/api/v1/conversations/{cid}/messages?limit=2", headers=self.h).json()["data"]
        self.assertEqual([m["sequence_no"] for m in d["items"]], [1, 2])
        self.assertEqual(d["next_cursor"], "2")


if __name__ == "__main__":
    unittest.main()
