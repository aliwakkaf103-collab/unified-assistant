"""First-message UX when the model cannot answer.

Found 2026-12-04 (chat-flow review): a missing model key or a provider error
made post_message swallow the exception and return success with no assistant
message - the user stared at a silent thread with no signal. Now a bilingual
fallback bubble is stored instead. Quota exhaustion still raises, so the
client gets 503 + Retry-After (S34) and parks a retryable failed bubble.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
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


class TestChatReplyFallback(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "chat-reply-fallback"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Strong-Fallback-Password-2026!",
                "display_name": "Fallback",
                "tenant_name": "Fallback WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-Fallback-Password-2026!"})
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

    def _new_conversation(self) -> str:
        c = self.client
        projects = c.get("/api/v1/projects", headers=self.headers).json()["data"]["items"]
        self.assertTrue(projects)
        conv = c.post("/api/v1/conversations", json={"project_id": projects[0]["id"], "title": "t"}, headers=self.headers)
        self.assertEqual(conv.status_code, 201, conv.text)
        return conv.json()["data"]["id"]

    def _patch_reply(self, exc: Exception):
        import app.conversations_api as main_module

        original = main_module._generate_chat_reply
        main_module._generate_chat_reply = lambda *a, **k: (_ for _ in ()).throw(exc)
        return main_module, original

    def test_missing_key_or_model_error_posts_bilingual_fallback(self) -> None:
        c = self.client
        conv_id = self._new_conversation()
        main_module, original = self._patch_reply(RuntimeError("At least one real LLM provider key is required"))
        try:
            posted = c.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "مرحبا"}, headers=self.headers)
        finally:
            main_module._generate_chat_reply = original
        self.assertEqual(posted.status_code, 202, posted.text)
        data = posted.json()["data"]
        self.assertEqual(data["reply_status"], "failed")
        self.assertTrue(data["reply_message_id"])

        msgs = c.get(f"/api/v1/conversations/{conv_id}/messages", headers=self.headers).json()["data"]["items"]
        self.assertEqual([m["sender_type"] for m in msgs], ["user", "agent"])
        self.assertEqual(msgs[0]["content"], "مرحبا")  # the user's message is never lost
        fallback = msgs[-1]["content"]
        # Visible in both languages: Levantine Arabic line and an English line.
        self.assertIn("خلل تقني", fallback)
        self.assertIn("technical problem", fallback)
        # The fallback is a plain bubble: no fake grounding chips.
        self.assertIn(json_loads_empty(msgs[-1]["attachments"]), ([],))

    def test_quota_exhaustion_still_returns_503_with_retry_copy(self) -> None:
        from providers.llm import LLMQuotaExhausted

        c = self.client
        conv_id = self._new_conversation()
        main_module, original = self._patch_reply(LLMQuotaExhausted("quota"))
        try:
            posted = c.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "شو الأخبار"}, headers=self.headers)
        finally:
            main_module._generate_chat_reply = original
        self.assertEqual(posted.status_code, 503, posted.text)
        body = posted.json()
        self.assertEqual(body["error"]["code"], "LLM_QUOTA_EXHAUSTED")
        # The 503 rolls the request back, so the user message is not stored:
        # the client keeps the text in a retryable failed bubble instead.
        msgs = c.get(f"/api/v1/conversations/{conv_id}/messages", headers=self.headers).json()["data"]["items"]
        self.assertEqual(msgs, [])

    def test_send_after_recovery_answers_normally(self) -> None:
        import app.conversations_api as main_module

        c = self.client
        conv_id = self._new_conversation()
        main_module, original = self._patch_reply(RuntimeError("provider down"))
        try:
            first = c.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "أول رسالة"}, headers=self.headers)
        finally:
            main_module._generate_chat_reply = original
        self.assertEqual(first.json()["data"]["reply_status"], "failed")
        # Model back: the next message gets a real reply (mock provider in dev).
        second = c.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "رجع الموديل؟"}, headers=self.headers)
        self.assertEqual(second.status_code, 202, second.text)
        self.assertEqual(second.json()["data"]["reply_status"], "sent")


def json_loads_empty(raw):
    import json

    try:
        return json.loads(raw or "[]")
    except (TypeError, ValueError):
        return raw


if __name__ == "__main__":
    unittest.main()
