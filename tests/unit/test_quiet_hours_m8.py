"""M8: quiet hours. Window maths (overnight, DST, zones), GET/PUT validation and isolation, creators flag
notifications created inside the window, the list endpoint reports them silenced only while it is open."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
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
from app.main import app  # noqa: E402
from app.quiet_hours import in_window, is_quiet_now, quiet_now  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from app.services.gmail_token_maintenance import _notify_once_daily  # noqa: E402
from worker.main import _insert_task_notification  # noqa: E402

_PW = "Strong-M8-Password-2026!"
URL = "/api/v1/notifications/quiet-hours"


def utc(h: int, m: int = 0, day: int = 4, month: int = 12) -> datetime:
    return datetime(2026, month, day, h, m, tzinfo=timezone.utc)


class TestWindowMath(unittest.TestCase):
    def test_same_day_window(self) -> None:
        kw = dict(start="13:00", end="15:00", tz="UTC")
        self.assertFalse(in_window(utc(12, 59), **kw))
        self.assertTrue(in_window(utc(13, 0), **kw))
        self.assertTrue(in_window(utc(14, 59), **kw))
        self.assertFalse(in_window(utc(15, 0), **kw))

    def test_overnight_window_wraps_midnight(self) -> None:
        kw = dict(start="22:00", end="07:00", tz="UTC")
        for h, m, expect in [(21, 59, False), (22, 0, True), (23, 30, True), (0, 0, True), (6, 59, True), (7, 0, False), (12, 0, False)]:
            self.assertEqual(in_window(utc(h, m), **kw), expect, (h, m))

    def test_zone_is_applied(self) -> None:
        # Damascus is UTC+3 in December: 20:00 UTC is 23:00 local.
        kw = dict(start="22:00", end="07:00", tz="Asia/Damascus")
        self.assertTrue(in_window(utc(20, 0), **kw))
        self.assertFalse(in_window(utc(12, 0), **kw))

    def test_dst_uses_local_wall_clock(self) -> None:
        kw = dict(start="22:00", end="07:00", tz="America/New_York")
        # Winter EST (UTC-5): 03:00 UTC is 22:00 local. Summer EDT (UTC-4): 03:00 UTC is 23:00 local, 02:00 UTC is 22:00.
        self.assertTrue(in_window(utc(3, 0, day=4, month=12), **kw))
        self.assertFalse(in_window(utc(2, 0, day=4, month=12), **kw))
        self.assertTrue(in_window(utc(2, 0, day=4, month=7), **kw))
        self.assertFalse(in_window(utc(1, 0, day=4, month=7), **kw))

    def test_degenerate_inputs_are_never_quiet(self) -> None:
        self.assertFalse(in_window(utc(23), start="10:00", end="10:00", tz="UTC"))
        self.assertFalse(in_window(utc(23), start="22:00", end="07:00", tz="Not/AZone"))

    def test_disabled_is_never_quiet(self) -> None:
        self.assertFalse(is_quiet_now({"enabled": False, "start": "00:00", "end": "23:59", "tz": "UTC"}, utc(12)))
        self.assertTrue(is_quiet_now({"enabled": True, "start": "00:00", "end": "23:59", "tz": "UTC"}, utc(12)))


def _register(client: TestClient, slug: str) -> tuple[dict[str, str], str]:
    email = f"{slug}@example.test"
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"})
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}, email


class TestQuietHoursApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.a, cls.a_email = _register(cls.client, "m8a")
        cls.b, cls.b_email = _register(cls.client, "m8b")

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

    def _ids(self, email: str) -> tuple[str, str]:
        with db_session() as conn:
            u = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            t = conn.execute("SELECT tenant_id FROM tenant_memberships WHERE user_id = ?", (u["id"],)).fetchone()
        return str(t["tenant_id"]), str(u["id"])

    def _put(self, headers, **over):
        body = {"enabled": True, "start": "22:00", "end": "07:00", "tz": "Asia/Damascus", **over}
        return self.client.put(URL, json=body, headers=headers)

    def test_requires_auth(self) -> None:
        self.assertEqual(self.client.get(URL).status_code, 401)
        self.assertEqual(self.client.put(URL, json={"enabled": True, "start": "22:00", "end": "07:00", "tz": "UTC"}).status_code, 401)

    def test_01_default_off_then_put_get_roundtrip(self) -> None:
        d = self.client.get(URL, headers=self.a).json()["data"]
        self.assertEqual((d["enabled"], d["start"], d["end"], d["active_now"]), (False, "22:00", "07:00", False))
        r = self._put(self.a, start="23:15", end="06:45")
        self.assertEqual(r.status_code, 200, r.text)
        d = self.client.get(URL, headers=self.a).json()["data"]
        self.assertEqual((d["enabled"], d["start"], d["end"], d["tz"]), (True, "23:15", "06:45", "Asia/Damascus"))

    def test_02_validation(self) -> None:
        for over in ({"start": "25:00"}, {"end": "7:00"}, {"start": "22:00", "end": "22:00"}, {"tz": "Mars/Base"}, {"start": "ab:cd"}):
            r = self._put(self.a, **over)
            self.assertEqual(r.status_code, 400, over)
            self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(self.client.put(URL, json={"enabled": "maybe", "start": "22:00", "end": "07:00", "tz": "UTC"}, headers=self.a).status_code, 422)
        self.assertEqual(self.client.put(URL, json={}, headers=self.a).status_code, 422)

    def test_03_isolated_between_users(self) -> None:
        self._put(self.a, start="20:00", end="21:00")
        d = self.client.get(URL, headers=self.b).json()["data"]
        self.assertFalse(d["enabled"])
        self.assertEqual(d["start"], "22:00")

    def test_04_put_writes_audit(self) -> None:
        self._put(self.a)
        tenant_id, _ = self._ids(self.a_email)
        with db_session(tenant_id=tenant_id) as conn:
            row = conn.execute("SELECT actor_type FROM audit_events WHERE tenant_id = ? AND action = 'notification.quiet_hours.update' LIMIT 1", (tenant_id,)).fetchone()
        self.assertEqual(row["actor_type"], "user")

    def test_05_creators_flag_inside_window_only_and_list_silences(self) -> None:
        tenant_id, user_id = self._ids(self.b_email)
        always = {"enabled": True, "start": "00:00", "end": "23:59", "tz": "UTC"}
        self.client.put(URL, json=always, headers=self.b)
        with db_session(tenant_id=tenant_id) as conn:
            self.assertTrue(quiet_now(conn, tenant_id=tenant_id, user_id=user_id, now_utc=utc(12)))
        # The rest runs on the real clock. [00:00, 23:59) excludes 23:59 UTC, which made this test
        # fail for one minute every day, so use a window centred on the current time instead
        # (4 hours wide, wraps past midnight when needed, never start == end).
        _now = datetime.now(timezone.utc)
        always = {
            "enabled": True,
            "start": (_now - timedelta(hours=2)).strftime("%H:%M"),
            "end": (_now + timedelta(hours=2)).strftime("%H:%M"),
            "tz": "UTC",
        }
        self.client.put(URL, json=always, headers=self.b)
        with db_session(tenant_id=tenant_id) as conn:
            _insert_task_notification(conn, tenant_id=tenant_id, user_id=user_id, title="done", body="b", task_id=str(uuid4()), now=utc_now())
            self.assertTrue(_notify_once_daily(conn, user_id=user_id, tenant_id=tenant_id, title="g", body="b", kind="expiring"))
        items = self.client.get("/api/v1/notifications", headers=self.b).json()["data"]["items"]
        self.assertEqual(len(items), 2)
        self.assertTrue(all(i["silenced"] for i in items))
        for i in items:
            self.assertTrue(json.loads(i["payload"])["quiet"])
        # Window switched off: same stored rows stop being silenced; nothing was lost.
        self.client.put(URL, json={**always, "enabled": False}, headers=self.b)
        items = self.client.get("/api/v1/notifications", headers=self.b).json()["data"]["items"]
        self.assertEqual(len(items), 2)
        self.assertFalse(any(i["silenced"] for i in items))
        # A notification created outside any window carries no flag.
        with db_session(tenant_id=tenant_id) as conn:
            _insert_task_notification(conn, tenant_id=tenant_id, user_id=user_id, title="later", body="b", task_id=str(uuid4()), now=utc_now())
        items = self.client.get("/api/v1/notifications", headers=self.b).json()["data"]["items"]
        newest = next(i for i in items if i["title"] == "later")
        self.assertNotIn("quiet", json.loads(newest["payload"]))

    def test_06_read_items_are_never_silenced(self) -> None:
        tenant_id, user_id = self._ids(self.b_email)
        always = {"enabled": True, "start": "00:00", "end": "23:59", "tz": "UTC"}
        self.client.put(URL, json=always, headers=self.b)
        with db_session(tenant_id=tenant_id) as conn:
            _insert_task_notification(conn, tenant_id=tenant_id, user_id=user_id, title="x", body="b", task_id=str(uuid4()), now=utc_now())
        self.assertEqual(self.client.post("/api/v1/notifications/read-all", headers=self.b).status_code, 200)
        items = self.client.get("/api/v1/notifications", headers=self.b).json()["data"]["items"]
        self.assertFalse(any(i["silenced"] for i in items))


if __name__ == "__main__":
    unittest.main()
