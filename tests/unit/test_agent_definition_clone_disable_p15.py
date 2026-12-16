"""P15: clone (always a new draft) and disable/enable (status 'deprecated', the Postgres-safe value) for agent definitions."""
from __future__ import annotations

import os
import unittest
from uuid import uuid4

from _sessions_common import login, make_db, register

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

B = "/api/v1/agents/definitions"


class TestP15(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.c = TestClient(app, raise_server_exceptions=False)
        cls.h = login(app, register(cls.c, "p15a"))["h"]
        cls.h2 = login(app, register(cls.c, "p15b"))["h"]
        cls.pid = cls.req("POST", "/api/v1/projects", json={"key": "p15", "name": "P15"}).json()["data"]["id"]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    @classmethod
    def req(cls, m, path, h=None, **kw):
        return TestClient(app, raise_server_exceptions=False).request(m, path, headers=h or cls.h, **kw)

    def _def(self, approved=False) -> str:
        r = self.req("POST", B, json={"project_id": self.pid, "key": f"k-{uuid4().hex[:6]}", "name": "Researcher", "capabilities": ["search"], "profile": {"tone": "formal"}, "policies": {"x": 1}, "max_autonomy_level": 3})
        self.assertEqual(r.status_code, 201, r.text)
        d = r.json()["data"]["id"]
        if approved:
            self.assertEqual(self.req("POST", f"{B}/{d}/approve", json={"version": 1, "review_note": "ok"}).status_code, 200)
        return d

    def test_clone_copies_settings_as_new_draft_never_approved(self) -> None:
        src = self._def(approved=True)
        r = self.req("POST", f"{B}/{src}/clone", json={})
        self.assertEqual(r.status_code, 201, r.text)
        d = r.json()["data"]
        self.assertEqual(d["status"], "draft")
        self.assertNotEqual(d["id"], src)
        self.assertEqual(d["name"], "Researcher (copy)")
        with db_session() as conn:
            row = conn.execute("SELECT * FROM agent_definitions WHERE id = ?", (d["id"],)).fetchone()
        self.assertEqual(int(row["max_autonomy_level"]), 3)
        self.assertIn("search", str(row["capabilities"]))
        self.assertIn("formal", str(row["profile"]))
        self.assertIsNone(row["approved_at"])
        # a draft cannot be launched
        self.assertEqual(self.req("POST", "/api/v1/agents/instances", json={"definition_id": d["id"]}).status_code, 409)

    def test_clone_with_same_key_bumps_version_and_custom_name(self) -> None:
        src = self._def()
        key = self.req("GET", B).json()["data"]["items"]
        skey = next(i["key"] for i in key if i["id"] == src)
        r = self.req("POST", f"{B}/{src}/clone", json={"key": skey, "name": "نسخة الباحث"})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["data"]["version"], 2)
        self.assertEqual(r.json()["data"]["name"], "نسخة الباحث")

    def test_disable_blocks_launch_enable_restores(self) -> None:
        d = self._def(approved=True)
        ok = self.req("POST", "/api/v1/agents/instances", json={"definition_id": d})
        self.assertEqual(ok.status_code, 202, ok.text)
        r = self.req("POST", f"{B}/{d}/disable")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["data"]["status"], "deprecated")
        self.assertEqual(self.req("POST", "/api/v1/agents/instances", json={"definition_id": d}).status_code, 409)
        self.assertFalse(self.req("POST", f"{B}/{d}/disable").json()["data"]["changed"])
        e = self.req("POST", f"{B}/{d}/enable")
        self.assertEqual(e.json()["data"]["status"], "approved")
        self.assertEqual(self.req("POST", "/api/v1/agents/instances", json={"definition_id": d}).status_code, 202)
        self.assertEqual(self.req("POST", f"{B}/{d}/enable").status_code, 409)

    def test_enable_of_never_approved_goes_back_to_draft(self) -> None:
        d = self._def()
        self.req("POST", f"{B}/{d}/disable")
        self.assertEqual(self.req("POST", f"{B}/{d}/enable").json()["data"]["status"], "draft")

    def test_only_allowed_statuses_for_postgres_check(self) -> None:
        d = self._def(approved=True)
        self.req("POST", f"{B}/{d}/disable")
        with db_session() as conn:
            st = conn.execute("SELECT status FROM agent_definitions WHERE id = ?", (d,)).fetchone()["status"]
        self.assertIn(st, ("draft", "approved", "deprecated", "archived"))

    def test_tenant_isolation_and_bad_ids(self) -> None:
        d = self._def()
        for act in ("clone", "disable", "enable"):
            self.assertEqual(self.req("POST", f"{B}/{d}/{act}", h=self.h2).status_code, 404, act)
            self.assertEqual(self.req("POST", f"{B}/not-a-uuid/{act}").status_code, 400, act)
            self.assertEqual(self.req("POST", f"{B}/{uuid4()}/{act}").status_code, 404, act)
        self.assertEqual(TestClient(app, raise_server_exceptions=False).post(f"{B}/{d}/disable").status_code, 401)


if __name__ == "__main__":
    unittest.main()
