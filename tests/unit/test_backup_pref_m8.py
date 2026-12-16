"""M8: monitor_backup is a notification preference and a muted owner gets no backup notification."""
from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone

from _sessions_common import login, make_db, register

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.notification_prefs import NOTIFICATION_TYPES  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from app.services import monitors  # noqa: E402

PREFS = "/api/v1/notifications/preferences"


class TestBackupPref(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = {k: os.environ.get(k) for k in ("DATABASE_URL", "A30_BACKUP_REPORT_TOKEN", "A30_BACKUP_REPORT_TENANT_ID")}
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.c = TestClient(app, raise_server_exceptions=False)
        cls.h = login(app, register(cls.c, "m8bp"))["h"]
        pid = cls.c.post("/api/v1/projects", json={"key": "bp", "name": "B"}, headers=cls.h).json()["data"]["id"]
        with db_session() as conn:
            cls.tid = str(conn.execute("SELECT tenant_id FROM projects WHERE id = ?", (pid,)).fetchone()["tenant_id"])
        os.environ["A30_BACKUP_REPORT_TOKEN"] = "x" * 40
        os.environ["A30_BACKUP_REPORT_TENANT_ID"] = cls.tid

    @classmethod
    def tearDownClass(cls) -> None:
        for k, v in cls._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def _count(self) -> int:
        with db_session(tenant_id=self.tid) as conn:
            return int(conn.execute("SELECT COUNT(*) AS n FROM notifications WHERE tenant_id = ? AND notification_type = 'monitor_backup'", (self.tid,)).fetchone()["n"])

    def test_listed_default_on_and_all_types_fit_one_put(self) -> None:
        self.assertIn("monitor_backup", NOTIFICATION_TYPES)
        items = {i["type"]: i["enabled"] for i in self.c.get(PREFS, headers=self.h).json()["data"]["items"]}
        self.assertTrue(items["monitor_backup"])
        self.assertEqual(self.c.put(PREFS, json={"preferences": {t: True for t in NOTIFICATION_TYPES}}, headers=self.h).status_code, 200)

    def test_muted_type_creates_nothing_then_unmuted_does(self) -> None:
        now = datetime.now(timezone.utc)
        self.assertEqual(self.c.put(PREFS, json={"preferences": {"monitor_backup": False}}, headers=self.h).status_code, 200)
        with db_session(tenant_id=self.tid) as conn:
            r = monitors.check_backup(conn, self.tid, now=now)
        self.assertEqual((r["problem"], r["notified"], self._count()), (1, 0, 0))
        self.c.put(PREFS, json={"preferences": {"monitor_backup": True}}, headers=self.h)
        with db_session(tenant_id=self.tid) as conn:
            r = monitors.check_backup(conn, self.tid, now=now)
        self.assertEqual((r["notified"], self._count()), (1, 1))


if __name__ == "__main__":
    unittest.main()
