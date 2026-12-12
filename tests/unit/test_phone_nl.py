"""Plain-language phone control (phone_nl). Based on ops 13/14 on top of op 12's queue: command timeouts/expiry + status transitions,
command-kind allowlist, and the approval policy for messages/calls/payments kinds."""
from __future__ import annotations

import os
import sys
import tempfile
import json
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
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-DC14-Password-2026!"


def _register(client: TestClient, slug: str) -> dict[str, str]:
    email = f"{slug}@example.test"
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"})
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


def _force_expire(command_id: str) -> None:
    with db_session() as conn:
        conn.execute("UPDATE device_commands SET expires_at = '2000-01-01T00:00:00Z' WHERE id = ?", (command_id,))


class NlPlanCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.owner = _register(cls.client, "nlowner-nlplan")
        cls.other = _register(cls.client, "nlother-nlplan")
        with db_session() as conn:
            conn.execute("UPDATE users SET access_tier = 'super_admin' WHERE email = ?", ("nlowner-nlplan@example.test",))

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def setUp(self) -> None:
        import app.phone_nl as pn

        pn._minute_limiter.reset()
        pn._day_limiter.reset()
        self.pn = pn
        r = TestClient(app, raise_server_exceptions=False).post("/api/v1/devices/enroll", headers=self.owner, json={"platform": "android", "device_name": "A30"})
        self.device_id = r.json()["data"]["id"]

    def plan(self, hdrs, text="x"):
        return TestClient(app, raise_server_exceptions=False).post(f"/api/v1/devices/{self.device_id}/nl-plan", headers=hdrs, json={"text": text})

    def test_parse_and_classify(self):
        pn = self.pn
        say, steps = pn.build_plan('```json\n{"say":"ok","steps":[{"kind":"device.torch","payload":{"on":true}},{"kind":"calls.place","payload":{}},{"kind":"rm -rf","payload":{}},{"kind":"device.open_app","payload":{"package":"com.android.vending"}},{"kind":"device.vibrate","payload":{"ms":99999}}]}\n```')
        self.assertEqual(say, "ok")
        self.assertEqual([s["verdict"] for s in steps], ["queue", "reject", "reject", "confirm", "reject"])
        self.assertEqual(steps[1]["reason"], "not_supported_on_phone_yet")
        self.assertEqual(steps[2]["reason"], "unknown_kind")
        self.assertEqual(pn.build_plan("not json"), ("", []))
        nine = pn.build_plan(json.dumps({"steps": [{"kind": "device.torch", "payload": {"on": True}}] * 9}))[1]
        self.assertEqual(len(nine), 9)  # no small cap
        huge = pn.build_plan(json.dumps({"steps": [{"kind": "device.torch", "payload": {"on": True}}] * 100}))[1]
        self.assertEqual(len(huge), pn.MAX_STEPS)

    def test_owner_only(self):
        self.pn._plan_with_gemini = lambda t: "{}"  # never reached
        self.assertEqual(self.plan(self.other).status_code, 403)

    def test_owner_plan_queues_safe_and_holds_risky(self):
        raw = json.dumps({"say": "تمام", "steps": [
            {"kind": "device.torch", "payload": {"on": True}},
            {"kind": "device.open_app", "payload": {"package": "com.whatsapp"}},
            {"kind": "device.open_app", "payload": {"package": "com.android.vending"}},
            {"kind": "messages.send", "payload": {"to": "1", "text": "hi"}},
        ]})
        orig = self.pn._plan_with_gemini
        self.pn._plan_with_gemini = lambda t: raw
        try:
            r = self.plan(self.owner, "شغل الكشاف وافتح واتساب")
        finally:
            self.pn._plan_with_gemini = orig
        self.assertEqual(r.status_code, 200, r.text)
        steps = r.json()["data"]["steps"]
        self.assertEqual([s["status"] for s in steps], ["queued", "queued", "pending_approval", "rejected"])
        listed = TestClient(app, raise_server_exceptions=False).get(f"/api/v1/devices/{self.device_id}/commands", headers=self.owner).json()["data"]["items"]
        self.assertEqual(len(listed), 3)
        with db_session() as conn:
            rows = conn.execute("SELECT metadata FROM audit_events WHERE action = 'device.nl_plan'").fetchall()
        self.assertTrue(rows)

    def test_rate_limited(self):
        orig = self.pn._plan_with_gemini
        self.pn._plan_with_gemini = lambda t: '{"say":"","steps":[]}'
        try:
            codes = [self.plan(self.owner).status_code for _ in range(8)]
        finally:
            self.pn._plan_with_gemini = orig
        self.assertEqual(codes[:6], [200] * 6)
        self.assertEqual(codes[6], 429)


if __name__ == "__main__":
    unittest.main()
