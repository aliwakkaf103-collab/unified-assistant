"""Unified slice 3c: the ported Korona smalltalk layer answers on the real reply path.

Greetings, thanks/bye and the capability question get deterministic answers
through the shared conversations service (web API and, by construction, the
Telegram adapter that posts through the same function); real questions still
reach the model path. Synthetic identities, no network.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers", "packages/persona"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402
from persona.smalltalk import CAPABILITY_ANSWER, GREETING_REPLIES  # noqa: E402


class TestSmalltalkWiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "unify-smalltalk"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Xq9#mZ2vL8pWfT4!",
                "display_name": "Small",
                "tenant_name": "Small WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Xq9#mZ2vL8pWfT4!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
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

    def test_greeting_gets_fixed_reply(self) -> None:
        data = self._post("كيفك")
        self.assertEqual(data["reply_status"], "sent")
        self.assertIn(data["reply_content"], GREETING_REPLIES)

    def test_capability_question_gets_capability_answer(self) -> None:
        with patch.dict(os.environ, {"MODEL_PROVIDER": "mock", "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_WEBHOOK_SECRET": ""}):
            data = self._post("شو فيك تساعدني")
        self.assertEqual(data["reply_content"], CAPABILITY_ANSWER)
        self.assertIn("تيليغرام والرسائل الصوتية عليه مو مفعّلين", data["reply_content"])
        self.assertIn("دردشة النموذج الحقيقي مو مفعّلة", data["reply_content"])

    def test_configured_capabilities_do_not_claim_live_verification(self) -> None:
        with patch.dict(os.environ, {"MODEL_PROVIDER": "gemini", "GEMINI_API_KEY": "dummy",
                                     "TELEGRAM_BOT_TOKEN": "dummy", "TELEGRAM_WEBHOOK_SECRET": "dummy"}):
            text = self._post("شو فيك تساعدني")["reply_content"]
        self.assertIn("لازم تربط محادثتك", text)
        self.assertIn("مهيّأة بمزوّد خارجي", text)
        self.assertNotIn("مو مفعّلة", text)

    def test_real_question_does_not_hit_smalltalk(self) -> None:
        data = self._post("شو سعر الذهب اليوم؟")
        self.assertEqual(data["reply_status"], "sent")
        self.assertNotEqual(data["reply_content"], CAPABILITY_ANSWER)
        self.assertNotIn(data["reply_content"], GREETING_REPLIES)


if __name__ == "__main__":
    unittest.main()
