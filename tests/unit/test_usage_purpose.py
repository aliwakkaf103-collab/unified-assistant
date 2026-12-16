"""Usage rows say what each model call was for (chat reply, title, smart search, ...)."""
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
from app.usage_purpose import PURPOSES, purpose_of  # noqa: E402
from providers.llm import LLMResponse  # noqa: E402
from providers.router import DEFAULT_MODEL_CATALOG  # noqa: E402


class _FakeRouter:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def generate_with_fallback(self, *, messages, task_type, **_kw):
        self.calls.append(task_type)
        content = {"conversation": "تمام", "memory_extraction": "[]", "conversation_search": '["سفر"]'}.get(task_type, "عنوان")
        resp = LLMResponse(content=content, provider="gemini", model="gemini-test", tokens_in=100, tokens_out=20, latency_ms=5)
        return resp, DEFAULT_MODEL_CATALOG[0], "test"


class TestPurposeHelpers(unittest.TestCase):
    def test_purpose_of(self) -> None:
        self.assertEqual(purpose_of("purpose:chat_title"), "chat_title")
        self.assertEqual(purpose_of("research_agent"), "task_run")  # worker rows
        self.assertEqual(purpose_of(None), "task_run")
        self.assertIn("chat_reply", PURPOSES)


class TestUsagePurposeApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "usage-purpose"
        pw = "Strong-Chat-Password-2026!"
        reg = cls.client.post("/api/v1/auth/register", json={"email": f"{slug}@example.test", "password": pw, "display_name": "U", "tenant_name": "U WS", "tenant_slug": slug})
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": pw})
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        cls.project_id = cls.client.get("/api/v1/projects", headers=cls.headers).json()["data"]["items"][0]["id"]

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _usage(self) -> list[dict]:
        return self.client.get("/api/v1/usage?limit=100", headers=self.headers).json()["data"]["items"]

    def test_chat_reply_and_search_are_recorded_with_purposes(self) -> None:
        import app.conversations_api as m

        fake = _FakeRouter()
        orig = m._get_chat_router
        m._get_chat_router = lambda: fake
        try:
            conv = self.client.post("/api/v1/conversations", json={"project_id": self.project_id}, headers=self.headers).json()["data"]
            posted = self.client.post(f"/api/v1/conversations/{conv['id']}/messages", json={"content": "رحلة إلى إسطنبول"}, headers=self.headers)
            self.assertEqual(posted.status_code, 202, posted.text)
            found = self.client.get("/api/v1/conversations/search?q=نتيجة+غير+موجودة", headers=self.headers)
            self.assertEqual(found.status_code, 200, found.text)
        finally:
            m._get_chat_router = orig
        rows = self._usage()
        by_purpose = {}
        for r in rows:
            by_purpose.setdefault(r["purpose"], []).append(r)
        self.assertIn("chat_reply", by_purpose)
        self.assertIn("chat_search", by_purpose)
        reply = by_purpose["chat_reply"][0]
        self.assertEqual(reply["agent_key"], "purpose:chat_reply")
        self.assertEqual((reply["tokens_in"], reply["tokens_out"]), (100, 20))
        self.assertGreater(float(reply["cost_usd"]), 0)
        self.assertEqual(reply["project_id"], self.project_id)
        self.assertEqual(len(by_purpose["chat_reply"]), fake.calls.count("conversation"))

    def test_failed_model_call_records_nothing(self) -> None:
        import app.conversations_api as m

        class Boom:
            def generate_with_fallback(self, **_kw):
                raise RuntimeError("down")

        before = len(self._usage())
        orig = m._get_chat_router
        m._get_chat_router = lambda: Boom()
        try:
            conv = self.client.post("/api/v1/conversations", json={"project_id": self.project_id}, headers=self.headers).json()["data"]
            posted = self.client.post(f"/api/v1/conversations/{conv['id']}/messages", json={"content": "مرحبا"}, headers=self.headers)
            self.assertEqual(posted.status_code, 202)
        finally:
            m._get_chat_router = orig
        self.assertEqual(len(self._usage()), before)


if __name__ == "__main__":
    unittest.main()
