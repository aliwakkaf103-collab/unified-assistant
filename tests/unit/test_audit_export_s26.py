"""S26: owner-only CSV audit export, capped, correctly escaped."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import db_session, init_db, utc_now  # noqa: E402
from app.audit_export import build_csv  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sessions_common import PW, login, register  # noqa: E402

OWNER, OTHER = "owner26@example.test", "other26@example.test"


class TestAuditExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = {k: os.environ.get(k) for k in ("DATABASE_URL", "A30_LOCKDOWN_ALLOWED_EMAILS")}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = OWNER
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        for slug, email in (("owner26", OWNER), ("other26", OTHER)):
            register(cls.client, slug)
        cls.owner = login(app, OWNER)
        cls.other = login(app, OTHER)
        me = cls.client.get("/api/v1/me", headers=cls.owner["h"]).json()["data"]
        cls.tid = me["active_tenant_id"]
        with db_session() as conn:
            conn.set_user_context(me["user"]["id"])
            conn.set_tenant_context(cls.tid)
            conn.execute("UPDATE users SET access_tier = 'super_admin' WHERE email = ?", (OWNER,))
            for i in range(3):
                conn.execute(
                    "INSERT INTO audit_events (id, tenant_id, actor_type, actor_id, action, resource_type, resource_id, outcome, correlation_id, trace_id, metadata, occurred_at) "
                    "VALUES (?, ?, 'user', ?, 'task.created', 'task', ?, 'success', ?, NULL, '{\"note\": \"with, comma\"}', ?)",
                    (str(uuid4()), cls.tid, me["user"]["id"], str(uuid4()), str(uuid4()), utc_now()),
                )

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        for k, v in cls._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_owner_gets_csv_with_header_and_rows(self) -> None:
        r = self.client.get("/api/v1/admin/audit-export", headers=self.owner["h"])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("text/csv", r.headers["content-type"])
        self.assertIn("attachment", r.headers["content-disposition"])
        lines = [ln for ln in r.text.splitlines() if ln]
        self.assertEqual(lines[0], "occurred_at,actor_type,actor_id,action,resource_type,resource_id,outcome,correlation_id,metadata")
        self.assertGreaterEqual(len(lines), 4)
        self.assertTrue(any("task.created" in ln for ln in lines[1:]))

    def test_non_owner_gets_403(self) -> None:
        r = self.client.get("/api/v1/admin/audit-export", headers=self.other["h"])
        self.assertEqual(r.status_code, 403)

    def test_anonymous_gets_401(self) -> None:
        r = TestClient(app, raise_server_exceptions=False).get("/api/v1/admin/audit-export")
        self.assertIn(r.status_code, (401, 403))

    def test_limit_is_capped(self) -> None:
        r = self.client.get("/api/v1/admin/audit-export?limit=1", headers=self.owner["h"])
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len([ln for ln in r.text.splitlines() if ln]), 2)  # header + 1 row
        r = self.client.get("/api/v1/admin/audit-export?limit=99999", headers=self.owner["h"])
        self.assertEqual(r.status_code, 422)

    def test_action_filter(self) -> None:
        r = self.client.get("/api/v1/admin/audit-export?action=no.such.action", headers=self.owner["h"])
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len([ln for ln in r.text.splitlines() if ln]), 1)  # header only

    def test_csv_escapes_commas_and_quotes(self) -> None:
        class R(dict):
            pass
        rows = [R(occurred_at="2026-01-01T00:00:00Z", actor_type="user", actor_id='a,"b"', action="x", resource_type="y",
                  resource_id=None, outcome="success", correlation_id='he said "hi"', metadata="{}")]
        text = build_csv(rows)
        self.assertIn('"a,""b"""', text)
        self.assertIn('"he said ""hi"""', text)


if __name__ == "__main__":
    unittest.main()
