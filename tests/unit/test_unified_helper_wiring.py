"""Unified slice: keyless helpers answer on the shared reply path (web + Telegram).

The weather helper is bound to a MockTransport client; the question goes
through the real conversations HTTP stack and gets real formatted numbers
without any model call. Synthetic identities, no network.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers", "packages/persona", "packages/helpers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402
from helpers import dispatch  # noqa: E402
from helpers.weather import Weather, WeatherSkill  # noqa: E402

PAYLOAD = {
    "current": {"temperature_2m": 17.6, "apparent_temperature": 15.9, "weather_code": 2},
    "daily": {"weather_code": [2, 61], "temperature_2m_max": [21.4, 18.2], "temperature_2m_min": [11.0, 9.7],
              "precipitation_probability_max": [5, 70]},
}


def _mock_client():
    def handler(req):
        if "geocoding" in str(req.url):
            return httpx.Response(200, json={"results": [{"name": "حلب", "latitude": 36.2, "longitude": 37.13}]})
        return httpx.Response(200, json=PAYLOAD)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


class TestHelperWiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "unify-helpers"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Xq9#mZ2vL8pWfT4!",
                "display_name": "Help",
                "tenant_name": "Help WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Xq9#mZ2vL8pWfT4!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        cls._old_factory = dispatch._skill_factory
        dispatch.set_skill_factory(lambda: [WeatherSkill(Weather(_mock_client()))])

    @classmethod
    def tearDownClass(cls) -> None:
        dispatch.set_skill_factory(cls._old_factory)
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _post(self, text: str) -> dict:
        c = self.client
        projects = c.get("/api/v1/projects", headers=self.headers).json()["data"]["items"]
        conv = c.post("/api/v1/conversations", json={"project_id": projects[0]["id"], "title": "t"}, headers=self.headers)
        self.assertEqual(conv.status_code, 201, conv.text)
        posted = c.post(f"/api/v1/conversations/{conv.json()['data']['id']}/messages", json={"content": text}, headers=self.headers)
        self.assertEqual(posted.status_code, 202, posted.text)
        return posted.json()["data"]

    def test_weather_question_gets_real_numbers(self) -> None:
        data = self._post("شو الطقس اليوم؟")
        reply = data["reply_content"]
        self.assertIn("دمشق", reply)
        self.assertIn("18°", reply)
        self.assertIn("العظمى 21°", reply)
        self.assertIn("غائم جزئيا", reply)

    def test_named_city_tomorrow(self) -> None:
        data = self._post("طقس حلب بكرة")
        reply = data["reply_content"]
        self.assertIn("حلب", reply)
        self.assertIn("بكرا", reply)
        self.assertIn("مطر خفيف", reply)

    def test_weather_question_also_answers_on_telegram(self) -> None:
        # Same helper layer through the Telegram adapter (it posts through the
        # same shared reply function). Proves the journey is genuinely shared,
        # not web-only.
        from unittest import mock

        from starlette.requests import Request

        from app import telegram_channel as tg
        from app.db import db_session
        from app.security import hash_token

        sent: list[tuple[str, str]] = []
        with db_session() as c:
            tenant_id = str(c.execute("SELECT id FROM tenants WHERE slug = 'unify-helpers'").fetchone()["id"])
            user_id = str(c.execute("SELECT id FROM users WHERE email = 'unify-helpers@example.test'").fetchone()["id"])
            c.execute(
                "INSERT INTO telegram_link_codes (id, tenant_id, user_id, code_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("lc-helpers", tenant_id, user_id, hash_token("HELPCODE"), "2999-01-01T00:00:00Z", "2026-12-12T00:00:00Z"),
            )
        req = Request({"type": "http", "method": "POST", "path": "/x", "headers": [], "query_string": b""})
        with mock.patch.object(tg, "send_typing", lambda *a, **k: None), mock.patch.object(tg, "_try_phone", return_value=None):
            tg._seen_updates.clear()
            out = tg.process_update({"update_id": 1, "message": {"text": "/start HELPCODE", "chat": {"id": 99, "type": "private"}}}, "unify-helpers", req, lambda cid, txt: sent.append((cid, txt)))
            self.assertEqual(out, "linked")
            out = tg.process_update({"update_id": 2, "message": {"text": "شو الطقس اليوم؟", "chat": {"id": 99, "type": "private"}}}, "unify-helpers", req, lambda cid, txt: sent.append((cid, txt)))
            self.assertEqual(out, "replied")
        replies = [t for _cid, t in sent]
        self.assertTrue(any("دمشق" in t and "العظمى 21°" in t for t in replies), replies)


if __name__ == "__main__":
    unittest.main()
