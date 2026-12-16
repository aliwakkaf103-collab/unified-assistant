"""Backup report ingest (off by default, token auth) and the check_backup monitor."""
from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from _sessions_common import login, make_db, register

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from app.services import monitors  # noqa: E402

URL = "/api/v1/ops/backup-report"
TOKEN = "t" * 40
NOW = datetime.now(timezone.utc)
GOOD = {"ok": True, "bytes": 1234, "table_data_entries": 47, "sha256": "a" * 64}


class TestBackupStatus(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = {k: os.environ.get(k) for k in ("DATABASE_URL", "A30_BACKUP_REPORT_TOKEN", "A30_BACKUP_REPORT_TENANT_ID")}
        os.environ["DATABASE_URL"] = DB_URL
        os.environ.pop("A30_BACKUP_REPORT_TOKEN", None)
        os.environ.pop("A30_BACKUP_REPORT_TENANT_ID", None)
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.c = TestClient(app, raise_server_exceptions=False)
        cls.h = login(app, register(cls.c, "m8bk"))["h"]
        pid = cls.c.post("/api/v1/projects", json={"key": "bk", "name": "B"}, headers=cls.h).json()["data"]["id"]
        with db_session() as conn:
            cls.tid = str(conn.execute("SELECT tenant_id FROM projects WHERE id = ?", (pid,)).fetchone()["tenant_id"])

    @classmethod
    def tearDownClass(cls) -> None:
        for k, v in cls._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def _on(self) -> None:
        os.environ["A30_BACKUP_REPORT_TOKEN"] = TOKEN
        os.environ["A30_BACKUP_REPORT_TENANT_ID"] = self.tid

    def _off(self) -> None:
        os.environ.pop("A30_BACKUP_REPORT_TOKEN", None)
        os.environ.pop("A30_BACKUP_REPORT_TENANT_ID", None)

    def _post(self, body, token=TOKEN):
        h = {"Authorization": f"Bearer {token}"} if token else {}
        return self.c.post(URL, json=body, headers=h)

    def _count(self, ntype) -> int:
        with db_session(tenant_id=self.tid) as conn:
            return int(conn.execute("SELECT COUNT(*) AS n FROM notifications WHERE tenant_id = ? AND notification_type = ?", (self.tid, ntype)).fetchone()["n"])

    def _reports(self) -> int:
        with db_session(tenant_id=self.tid) as conn:
            return int(conn.execute("SELECT COUNT(*) AS n FROM audit_events WHERE tenant_id = ? AND action = 'backup.reported'", (self.tid,)).fetchone()["n"])

    def test_01_off_by_default_is_404_even_with_a_token(self) -> None:
        self._off()
        self.assertEqual(self._post(GOOD).status_code, 404)
        os.environ["A30_BACKUP_REPORT_TOKEN"] = TOKEN  # tenant unset: still off
        self.assertEqual(self._post(GOOD).status_code, 404)
        self._off()
        self.assertEqual(self._reports(), 0)

    def test_02_token_required_and_validated(self) -> None:
        self._on()
        try:
            self.assertEqual(self._post(GOOD, token=None).status_code, 401)
            self.assertEqual(self._post(GOOD, token="wrong").status_code, 401)
            self.assertEqual(self._post({**GOOD, "sha256": "zz"}).status_code, 400)
            self.assertEqual(self._post({"bytes": 1}).status_code, 422)
            self.assertEqual(self._post({**GOOD, "bytes": -1}).status_code, 422)
            self.assertEqual(self._reports(), 0)
            self.assertEqual(self._post(GOOD).status_code, 201)
            self.assertEqual(self._post({"ok": False}).status_code, 201)
            self.assertEqual(self._reports(), 2)
        finally:
            self._off()

    def test_03_monitor_only_when_configured(self) -> None:
        self._off()
        with db_session(tenant_id=self.tid) as conn:
            self.assertEqual(monitors.check_backup(conn, self.tid, now=NOW)["problem"], 0)

    def test_04_monitor_states(self) -> None:
        self._on()
        try:
            with db_session(tenant_id=self.tid) as conn:
                conn.execute("DELETE FROM notifications WHERE tenant_id = ?", (self.tid,))
                # a failure is the newest report (from test_02 if it ran first, else none): either way it is a problem
                first = monitors.check_backup(conn, self.tid, now=NOW)
                second = monitors.check_backup(conn, self.tid, now=NOW)
            self.assertEqual((first["problem"], first["notified"], second["notified"]), (1, 1, 0))
            self.assertEqual(self._count("monitor_backup"), 1)
            self.assertEqual(self._post(GOOD).status_code, 201)
            with db_session(tenant_id=self.tid) as conn:
                self.assertEqual(monitors.check_backup(conn, self.tid, now=NOW + timedelta(seconds=5))["problem"], 0)
                stale = monitors.check_backup(conn, self.tid, now=NOW + timedelta(days=9))
            self.assertEqual((stale["problem"], stale["notified"]), (1, 1))
        finally:
            self._off()

    def test_05_other_tenants_unaffected(self) -> None:
        self._on()
        try:
            with db_session(tenant_id=self.tid) as conn:
                self.assertEqual(monitors.check_backup(conn, "00000000-0000-0000-0000-000000000000", now=NOW)["problem"], 0)
        finally:
            self._off()

    def test_06_script_reports_never_break_exit_and_carry_no_paths(self) -> None:
        src = (Path(__file__).resolve().parents[2] / "scripts/neon_backup.py").read_text()
        self.assertIn("def report(", src)
        self.assertIn("backup report not delivered", src)
        self.assertIn('{"ok": False}', src)
        self.assertNotIn('"file": enc}', src.split("def report(")[1].split("def main(")[0])


if __name__ == "__main__":
    unittest.main()
