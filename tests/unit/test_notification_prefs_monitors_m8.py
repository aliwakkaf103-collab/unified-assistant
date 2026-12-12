"""M8: the two monitor notification types are listed in preferences and can be muted per user."""
from __future__ import annotations

import os
import unittest

from _sessions_common import login, make_db, register

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.notification_prefs import NOTIFICATION_TYPES  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

URL = "/api/v1/notifications/preferences"


class TestMonitorPrefs(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.c = TestClient(app, raise_server_exceptions=False)
        cls.a = login(app, register(cls.c, "m8pa"))["h"]
        cls.b = login(app, register(cls.c, "m8pb"))["h"]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def _types(self, h) -> dict[str, bool]:
        return {i["type"]: i["enabled"] for i in self.c.get(URL, headers=h).json()["data"]["items"]}

    def test_types_listed_default_on(self) -> None:
        self.assertIn("monitor_stuck_tasks", NOTIFICATION_TYPES)
        self.assertIn("monitor_site_down", NOTIFICATION_TYPES)
        t = self._types(self.b)  # b is never muted by the other tests
        self.assertTrue(t["monitor_stuck_tasks"] and t["monitor_site_down"])

    def test_mute_one_per_user_only(self) -> None:
        r = self.c.put(URL, json={"preferences": {"monitor_site_down": False}}, headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(self._types(self.a)["monitor_site_down"])
        self.assertTrue(self._types(self.a)["monitor_stuck_tasks"])
        self.assertTrue(self._types(self.b)["monitor_site_down"])

    def test_all_types_fit_in_one_put(self) -> None:
        r = self.c.put(URL, json={"preferences": {t: True for t in NOTIFICATION_TYPES}}, headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.c.put(URL, json={"preferences": {"nope": False}}, headers=self.a).status_code, 400)


if __name__ == "__main__":
    unittest.main()
