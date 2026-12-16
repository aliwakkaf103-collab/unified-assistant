"""M8 per-source monitors: stuck tasks and site down. Read-only, notification dedupe, owners only, quiet flag, flag off by default."""
from __future__ import annotations

import json
import os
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
from app.services import monitors  # noqa: E402
import worker.main as wm  # noqa: E402

NOW = datetime.now(timezone.utc)


class TestMonitors(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.c = TestClient(app, raise_server_exceptions=False)
        cls.ea = register(cls.c, "m8ma")
        cls.h = login(app, cls.ea)["h"]
        cls.pid = cls.c.post("/api/v1/projects", json={"key": "m8m", "name": "M"}, headers=cls.h).json()["data"]["id"]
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

    def _task(self, status, age_h) -> str:
        tid = str(uuid4())
        ts = (NOW - timedelta(hours=age_h)).isoformat()
        with db_session(tenant_id=self.tid) as conn:
            conn.execute(
                "INSERT INTO tasks (id, tenant_id, project_id, created_by, title, status, operation_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (tid, self.tid, self.pid, self.uid, "t", status, str(uuid4()), ts, ts),
            )
        return tid

    def _count(self, ntype) -> int:
        with db_session(tenant_id=self.tid) as conn:
            return int(conn.execute("SELECT COUNT(*) AS n FROM notifications WHERE tenant_id = ? AND notification_type = ?", (self.tid, ntype)).fetchone()["n"])

    def test_00_nothing_stuck_no_notification(self) -> None:
        self._task("running", 1)
        self._task("completed", 99)
        with db_session(tenant_id=self.tid) as conn:
            self.assertEqual(monitors.check_stuck_tasks(conn, self.tid)["stuck"], 0)
        self.assertEqual(self._count("monitor_stuck_tasks"), 0)

    def test_01_stuck_notifies_once_per_day_and_does_not_touch_tasks(self) -> None:
        t = self._task("running", 48)
        with db_session(tenant_id=self.tid) as conn:
            first = monitors.check_stuck_tasks(conn, self.tid)
            second = monitors.check_stuck_tasks(conn, self.tid)
            status = conn.execute("SELECT status FROM tasks WHERE id = ?", (t,)).fetchone()["status"]
        self.assertGreaterEqual(first["stuck"], 1)
        self.assertEqual((first["notified"], second["notified"]), (1, 0))
        self.assertEqual(status, "running")
        self.assertEqual(self._count("monitor_stuck_tasks"), 1)

    def test_02_site_down_owner_dedupe_and_bucket(self) -> None:
        url = "https://example.invalid/health"
        with db_session(tenant_id=self.tid) as conn:
            ok = monitors.check_sites(conn, self.tid, [url], fetch=lambda u: 200, now=NOW)
            down = monitors.check_sites(conn, self.tid, [url], fetch=lambda u: 0, now=NOW)
            again = monitors.check_sites(conn, self.tid, [url], fetch=lambda u: 503, now=NOW)
            later = monitors.check_sites(conn, self.tid, [url], fetch=lambda u: 0, now=NOW + timedelta(hours=7))
        self.assertEqual((ok["down"], ok["notified"]), (0, 0))
        self.assertEqual((down["down"], down["notified"]), (1, 1))
        self.assertEqual(again["notified"], 0)
        self.assertEqual(later["notified"], 1)
        self.assertEqual(self._count("monitor_site_down"), 2)

    def test_03_quiet_window_flags_payload(self) -> None:
        self.c.put("/api/v1/notifications/quiet-hours", json={"enabled": True, "start": "00:00", "end": "23:59", "tz": "UTC"}, headers=self.h)
        with db_session(tenant_id=self.tid) as conn:
            monitors.check_sites(conn, self.tid, ["https://quiet.invalid/"], fetch=lambda u: 0, now=NOW.replace(hour=12))
            row = conn.execute("SELECT payload FROM notifications WHERE tenant_id = ? AND payload LIKE ?", (self.tid, "%quiet.invalid%")).fetchone()
        self.assertTrue(json.loads(row["payload"])["quiet"])

    def test_03b_muted_type_is_not_created(self) -> None:
        self.c.put("/api/v1/notifications/preferences", json={"preferences": {"monitor_site_down": False}}, headers=self.h)
        try:
            before = self._count("monitor_site_down")
            with db_session(tenant_id=self.tid) as conn:
                r = monitors.check_sites(conn, self.tid, ["https://muted.invalid/"], fetch=lambda u: 0, now=NOW)
            self.assertEqual((r["down"], r["notified"]), (1, 0))
            self.assertEqual(self._count("monitor_site_down"), before)
            # the other monitor type is unaffected
            self._task("running", 72)
            with db_session(tenant_id=self.tid) as conn:
                monitors.check_stuck_tasks(conn, self.tid, now=NOW + timedelta(days=30))
            self.assertGreaterEqual(self._count("monitor_stuck_tasks"), 1)
        finally:
            self.c.put("/api/v1/notifications/preferences", json={"preferences": {"monitor_site_down": True}}, headers=self.h)

    def test_04_default_fetch_rejects_non_http(self) -> None:
        self.assertEqual(monitors.default_fetch("file:///etc/passwd"), 0)
        self.assertEqual(monitors.default_fetch("ftp://x/"), 0)

    def test_05_worker_flag_off_by_default_and_never_raises(self) -> None:
        self.assertFalse(wm.MONITORS_ENABLED)
        self.assertIsNone(wm.run_monitors_safely())
        orig = monitors.run_monitors
        monitors.run_monitors = lambda: (_ for _ in ()).throw(RuntimeError("x"))
        try:
            self.assertIsNone(wm.run_monitors_safely(enabled=True))
        finally:
            monitors.run_monitors = orig
        src = (Path(__file__).resolve().parents[2] / "apps/worker/worker/main.py").read_text()
        self.assertIn('"A30_MONITORS_ENABLED", "false"', src)
        self.assertIn("if MONITORS_ENABLED and (last_monitors", src)

    def test_06_run_monitors_end_to_end(self) -> None:
        stats = monitors.run_monitors(urls=[], now=NOW + timedelta(days=2))
        self.assertGreaterEqual(stats["tenants"], 1)


if __name__ == "__main__":
    unittest.main()
