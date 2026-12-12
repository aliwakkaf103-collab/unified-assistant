"""Chat action-claim guard: the assistant must never claim an action it did not perform.

Found by the live smoke test (2026-12-05): the chat assistant answered an action
request with "I created the task" although the chat path performs no tool calls
and nothing was created. The guard is two layers: an honesty rule pinned in both
system prompts, and a post-filter that replaces any reply still claiming a
completed or promised action with a plain fallback that points to the Tasks screen.
No live model call is made by these tests.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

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
from app.conversations_api import (  # noqa: E402
    _CHAT_ACTION_HONESTY_RULE,
    _chat_system_prompt,
    _guard_action_claims,
    CHAT_ACTION_CLAIM_FALLBACK,
)
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402


class TestPromptPin(unittest.TestCase):
    """The honesty rule stays in both prompts; a silent edit fails this test."""

    def test_rule_text_pinned(self) -> None:
        self.assertEqual(
            _CHAT_ACTION_HONESTY_RULE,
            "أبداً ما تقول إنك أنشأت أو جدولت أو حددت أو بعتّت أو خزّنت أو ذكّرت بشي: "
            "الدردشة هون ما فيها تنفيذ أوامر حقيقي، وأي ادعاء إنو صار شي يكون كذب. "
            "إذا طلب منك ينفّذ شي، قوله بصراحة إنو التنفيذ ما بينعمل من هون ودلّه على شاشة المهام.",
        )

    def test_owner_prompt_contains_rule(self) -> None:
        self.assertIn(_CHAT_ACTION_HONESTY_RULE, _chat_system_prompt(True, "سامي"))

    def test_member_prompt_contains_rule(self) -> None:
        self.assertIn(_CHAT_ACTION_HONESTY_RULE, _chat_system_prompt(False, "Sami"))


class TestGuardUnit(unittest.TestCase):
    def test_past_tense_claims_replaced(self) -> None:
        claims = [
            "تمام، أنشأتلك المهمة وأضفتها ع قائمتك ✅",
            "خلص، جدولتلك موعد بكرة الساعة ٥",
            "بعتّت الإيميل لفريقك",
            "خزّنت الملاحظة عندك",
            "ذكّرتك فيها، ما تنسى",
            "حجزتلك الطاولة",
            "تم إنشاء المهمة بنجاح",
            "تمت إضافة التذكير",
            "انحفظ النص عندك",
            "قمت بإرسال الطلب",
        ]
        for text in claims:
            with self.subTest(text=text):
                self.assertEqual(_guard_action_claims(text), CHAT_ACTION_CLAIM_FALLBACK)

    def test_future_promises_replaced(self) -> None:
        for text in ["رح أذكّرك بكرة", "رح أضيفها على المهام", "بذكّرك قبل الموعد"]:
            with self.subTest(text=text):
                self.assertEqual(_guard_action_claims(text), CHAT_ACTION_CLAIM_FALLBACK)

    def test_english_claims_replaced(self) -> None:
        for text in ["Done, I created the task for you", "I've scheduled it for tomorrow", "I'll remind you at 5"]:
            with self.subTest(text=text):
                self.assertEqual(_guard_action_claims(text), CHAT_ACTION_CLAIM_FALLBACK)

    def test_honest_replies_untouched(self) -> None:
        honest = [
            "شو رأيك نضيف مهمة جديدة؟ احكيلي التفاصيل",
            "ما بقدر نفّذ هالشي من هون، جرب شاشة المهام",
            "بكرة الطقس منيح حسب آخر نشرة",
            "هلق عندك ٣ مهام مفتوحة حسب القائمة",
            "أكيد، كيف بقدر ساعدك؟",
            CHAT_ACTION_CLAIM_FALLBACK,  # the fallback itself must not re-trigger
        ]
        for text in honest:
            with self.subTest(text=text):
                self.assertEqual(_guard_action_claims(text), text)


class TestGuardEndToEnd(unittest.TestCase):
    """A fake provider that returns a claim gets its reply replaced at the endpoint."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "claim-guard"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Strong-Claim-Password-2026!",
                "display_name": "Claim",
                "tenant_name": "Claim WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-Claim-Password-2026!"})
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

    def test_fake_provider_claim_is_replaced(self) -> None:
        import app.conversations_api as main_module

        projects = self.client.get("/api/v1/projects", headers=self.headers).json()["data"]["items"]
        conv = self.client.post("/api/v1/conversations", json={"project_id": projects[0]["id"], "title": "t"}, headers=self.headers)
        assert conv.status_code == 201, conv.text
        conv_id = conv.json()["data"]["id"]

        fake_resp = SimpleNamespace(content="تمام، أنشأتلك المهمة وأضفتها على قائمتك ✅")
        original = main_module.tracked_generate
        main_module.tracked_generate = lambda *a, **k: (fake_resp, None, None)
        try:
            posted = self.client.post(
                f"/api/v1/conversations/{conv_id}/messages",
                json={"content": "ضيف مهمة: اتصل بالمحامي"},
                headers=self.headers,
            )
        finally:
            main_module.tracked_generate = original

        self.assertEqual(posted.status_code, 202, posted.text)
        data = posted.json()["data"]
        self.assertEqual(data["reply_status"], "sent")
        self.assertEqual(data["reply_content"], CHAT_ACTION_CLAIM_FALLBACK)
        self.assertNotIn("أنشأت", data["reply_content"])

        msgs = self.client.get(f"/api/v1/conversations/{conv_id}/messages", headers=self.headers).json()["data"]["items"]
        self.assertEqual([m["sender_type"] for m in msgs], ["user", "agent"])
        self.assertEqual(msgs[-1]["content"], CHAT_ACTION_CLAIM_FALLBACK)

    def test_fake_provider_honest_reply_passes_through(self) -> None:
        import app.conversations_api as main_module

        projects = self.client.get("/api/v1/projects", headers=self.headers).json()["data"]["items"]
        conv = self.client.post("/api/v1/conversations", json={"project_id": projects[0]["id"], "title": "t2"}, headers=self.headers)
        assert conv.status_code == 201, conv.text
        conv_id = conv.json()["data"]["id"]

        honest = "ما بقدر نفّذ هالشي من الدردشة، بس بحضّرلك النص إذا بدك"
        fake_resp = SimpleNamespace(content=honest)
        original = main_module.tracked_generate
        main_module.tracked_generate = lambda *a, **k: (fake_resp, None, None)
        try:
            posted = self.client.post(
                f"/api/v1/conversations/{conv_id}/messages",
                json={"content": "ضيف مهمة: راجع العقد"},
                headers=self.headers,
            )
        finally:
            main_module.tracked_generate = original

        self.assertEqual(posted.status_code, 202, posted.text)
        self.assertEqual(posted.json()["data"]["reply_content"], honest)


if __name__ == "__main__":
    unittest.main()
