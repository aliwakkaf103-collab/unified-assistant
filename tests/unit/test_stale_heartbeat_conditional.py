from __future__ import annotations

import contextlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"

from app.db import db_session, init_db  # noqa: E402
from worker import main as worker_main  # noqa: E402


class _Fresh:
    """Agent heartbeats between the stale SELECT and the UPDATE."""

    def __init__(self, conn):
        self._c, self._done = conn, False

    def execute(self, sql, params=()):
        if not self._done and sql.lstrip().upper().startswith("UPDATE AGENT_INSTANCES"):
            self._done = True
            self._c.execute("UPDATE agent_instances SET last_heartbeat_at = '2999-01-01T00:00:00Z' WHERE id = 'hb1'")
        return self._c.execute(sql, params)

    def __getattr__(self, n):
        return getattr(self._c, n)


class TestStaleHeartbeatConditional(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(os.environ["DATABASE_URL"])

    @classmethod
    def tearDownClass(cls):
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

    def test_fresh_heartbeat_wins_the_race(self):
        with db_session() as conn:
            tid = str(conn.execute("SELECT id FROM tenants LIMIT 1").fetchone()["id"])
            conn.execute("PRAGMA foreign_keys = OFF")
            conn.execute(
                "INSERT INTO agent_instances (id, tenant_id, project_id, definition_id, definition_version, state, last_heartbeat_at, operation_id, created_at, updated_at)"
                " VALUES ('hb1', ?, 'p', 'd', 1, 'running', '2020-01-01T00:00:00Z', 'op', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
                (tid,),
            )
        real = worker_main.db_session

        @contextlib.contextmanager
        def wrapped(*a, **kw):
            with real(*a, **kw) as c:
                yield _Fresh(c)

        with patch.object(worker_main, "_active_tenant_ids", return_value=[tid]), patch.object(worker_main, "db_session", wrapped):
            self.assertEqual(worker_main.check_stale_agent_heartbeats(), 0)
        with db_session() as conn:
            self.assertEqual(conn.execute("SELECT state FROM agent_instances WHERE id='hb1'").fetchone()["state"], "running")

    def test_truly_stale_agent_still_degraded(self):
        with db_session() as conn:
            tid = str(conn.execute("SELECT id FROM tenants LIMIT 1").fetchone()["id"])
            conn.execute("PRAGMA foreign_keys = OFF")
            conn.execute(
                "INSERT INTO agent_instances (id, tenant_id, project_id, definition_id, definition_version, state, last_heartbeat_at, operation_id, created_at, updated_at)"
                " VALUES ('hb2', ?, 'p', 'd', 1, 'running', '2020-01-01T00:00:00Z', 'op', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
                (tid,),
            )
        with patch.object(worker_main, "_active_tenant_ids", return_value=[tid]):
            self.assertGreaterEqual(worker_main.check_stale_agent_heartbeats(), 1)
        with db_session() as conn:
            self.assertEqual(conn.execute("SELECT state FROM agent_instances WHERE id='hb2'").fetchone()["state"], "degraded")


if __name__ == "__main__":
    unittest.main()
