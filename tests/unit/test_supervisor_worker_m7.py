"""M7: the worker wiring of the supervisor scan. Off by default, records findings when on, never raises."""
from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from _sessions_common import login, make_db, register

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db, utc_now  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
import worker.main as wm  # noqa: E402


class TestSupervisorWorker(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        c = TestClient(app, raise_server_exceptions=False)
        h = login(app, register(c, "m7w"))["h"]
        cls.pid = c.post("/api/v1/projects", json={"key": "m7w", "name": "W"}, headers=h).json()["data"]["id"]
        cls.h = h
        with db_session() as conn:
            p = conn.execute("SELECT tenant_id, owner_id FROM projects WHERE id = ?", (cls.pid,)).fetchone()
        cls.tid, cls.uid = str(p["tenant_id"]), str(p["owner_id"])

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def _late_task(self) -> str:
        tid, now = str(uuid4()), utc_now()
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        with db_session(tenant_id=self.tid) as conn:
            conn.execute(
                "INSERT INTO tasks (id, tenant_id, project_id, created_by, title, status, deadline_at, operation_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (tid, self.tid, self.pid, self.uid, "late", "running", past, str(uuid4()), now, now),
            )
        return tid

    def _open(self) -> list[str]:
        with db_session(tenant_id=self.tid) as conn:
            return [str(r["task_id"]) for r in conn.execute("SELECT task_id FROM supervisor_findings WHERE tenant_id = ? AND resolved_at IS NULL", (self.tid,)).fetchall()]

    def test_flag_defaults_off(self) -> None:
        self.assertFalse(wm.SUPERVISOR_SCAN_ENABLED)
        t = self._late_task()
        self.assertIsNone(wm.run_supervisor_scan_safely())
        self.assertNotIn(t, self._open())

    def test_enabled_records_findings_once_and_never_touches_the_task(self) -> None:
        t = self._late_task()
        self.assertGreaterEqual(wm.run_supervisor_scan_safely(enabled=True) or 0, 1)
        self.assertIn(t, self._open())
        self.assertEqual(wm.run_supervisor_scan_safely(enabled=True), 0)
        with db_session(tenant_id=self.tid) as conn:
            self.assertEqual(conn.execute("SELECT status FROM tasks WHERE id = ?", (t,)).fetchone()["status"], "running")

    def test_never_raises(self) -> None:
        orig = wm._active_tenant_ids
        wm._active_tenant_ids = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            self.assertIsNone(wm.run_supervisor_scan_safely(enabled=True))
        finally:
            wm._active_tenant_ids = orig

    def test_loop_wiring_is_gated(self) -> None:
        src = (Path(__file__).resolve().parents[2] / "apps/worker/worker/main.py").read_text()
        self.assertIn("if SUPERVISOR_SCAN_ENABLED and (last_supervisor_scan", src)
        self.assertIn('"A30_SUPERVISOR_SCAN_ENABLED", "false"', src)


if __name__ == "__main__":
    unittest.main()
