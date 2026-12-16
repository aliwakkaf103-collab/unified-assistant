"""Conversation list previews (newest activity first) and ranked conversation search."""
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
from app.conv_search import find_marks, make_snippet, normalize, parse_expansion, tokenize  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402


class TestPureHelpers(unittest.TestCase):
    def test_arabic_folding_and_tokens(self) -> None:
        self.assertEqual(normalize("أحمد إبراهيم آمنة المدرسة"), "احمد ابراهيم امنه المدرسه")
        self.assertEqual(tokenize("  ميزانيّة المشروع، ميزانيّة! a "), ["ميزانيه", "المشروع"])

    def test_marks_align_with_original_text(self) -> None:
        text = "عندي اجتماع المدرسة غداً"
        marks = find_marks(text, tokenize("مدرسه"))
        self.assertEqual(len(marks), 1)
        s, e = marks[0]
        self.assertEqual(text[s:e], "مدرسة")  # folded match maps back onto the original spelling

    def test_snippet_has_ellipsis_and_shifted_marks(self) -> None:
        text = "x " * 80 + "budget review notes " + "y " * 80
        snippet, marks = make_snippet(text, ["budget"])
        self.assertTrue(snippet.startswith("…") and snippet.endswith("…"))
        s, e = marks[0]
        self.assertEqual(snippet[s:e], "budget")

    def test_parse_expansion(self) -> None:
        self.assertEqual(parse_expansion('["سفر", "رحلة"]'), ["سفر", "رحلة"])
        self.assertEqual(parse_expansion("سفر، رحلة"), ["سفر", "رحلة"])


class TestSearchApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        cls.users = {}
        for slug in ("conv-search-a", "conv-search-b"):
            reg = cls.client.post(
                "/api/v1/auth/register",
                json={"email": f"{slug}@example.test", "password": "Strong-Chat-Password-2026!", "display_name": slug, "tenant_name": slug, "tenant_slug": slug},
            )
            assert reg.status_code == 201, reg.text
            login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-Chat-Password-2026!"})
            assert login.status_code == 200, login.text
            headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
            pid = cls.client.get("/api/v1/projects", headers=headers).json()["data"]["items"][0]["id"]
            cls.users[slug] = (headers, pid)
        cls.ha, cls.pa = cls.users["conv-search-a"]
        cls.hb, cls.pb = cls.users["conv-search-b"]
        cls.c_trip = cls._chat(cls.ha, cls.pa, "رحلة", "بدي أخطط لرحلة إلى إسطنبول مع العائلة", "حجز الطيران أولاً")
        cls.c_budget = cls._chat(cls.ha, cls.pa, "الميزانية", "راجع ميزانية المشروع الشهرية", "تم، الميزانية 100% ضمن الحد")
        cls.c_other = cls._chat(cls.hb, cls.pb, "سري", "ميزانية الشركة الأخرى", "ok")

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    @classmethod
    def _chat(cls, headers, pid, title, user_text, reply) -> str:
        import app.conversations_api as m

        conv = cls.client.post("/api/v1/conversations", json={"project_id": pid, "title": title}, headers=headers).json()["data"]["id"]
        orig_r, orig_t = m._generate_chat_reply, m._generate_title_text
        m._generate_chat_reply = lambda *a, **k: (reply, [])
        m._generate_title_text = lambda _p: "x"
        try:
            r = cls.client.post(f"/api/v1/conversations/{conv}/messages", json={"content": user_text}, headers=headers)
            assert r.status_code == 202, r.text
        finally:
            m._generate_chat_reply, m._generate_title_text = orig_r, orig_t
        return conv

    def _search(self, q, headers=None, **params):
        r = self.client.get("/api/v1/conversations/search", params={"q": q, **params}, headers=headers or self.ha)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["data"]

    def test_list_has_preview_and_newest_first(self) -> None:
        items = self.client.get("/api/v1/conversations", headers=self.ha).json()["data"]["items"]
        by_id = {i["id"]: i for i in items}
        self.assertEqual(by_id[self.c_trip]["last_message"], "حجز الطيران أولاً")
        self.assertEqual(by_id[self.c_trip]["last_message_sender"], "agent")
        ids = [i["id"] for i in items]
        self.assertLess(ids.index(self.c_budget), ids.index(self.c_trip))  # more recent activity first

    def test_content_match_with_arabic_variants_and_marks(self) -> None:
        data = self._search("اسطنبول", ai=False)  # typed without the hamza the message uses
        self.assertEqual([i["conversation_id"] for i in data["items"]], [self.c_trip])
        item = data["items"][0]
        self.assertEqual(data["mode"], "text")
        s, e = item["marks"][0]
        self.assertEqual(item["snippet"][s:e], "إسطنبول")
        self.assertTrue(item["message_id"])

    def test_title_match_and_ranking(self) -> None:
        data = self._search("ميزانية", ai=False)
        self.assertEqual(data["items"][0]["conversation_id"], self.c_budget)
        self.assertTrue(data["items"][0]["title_match"])

    def test_tenant_isolation(self) -> None:
        ids = [i["conversation_id"] for i in self._search("ميزانية", ai=False)["items"]]
        self.assertNotIn(self.c_other, ids)
        self.assertEqual(self._search("سري", headers=self.ha, ai=False)["items"], [])

    def test_like_wildcards_are_literal(self) -> None:
        self.assertEqual(self._search("%%", ai=False)["items"], [])
        self.assertEqual(self._search("100%", ai=False)["items"][0]["conversation_id"], self.c_budget)

    def test_ai_expansion_finds_related_wording_and_failure_falls_back(self) -> None:
        import app.conversations_api as m

        orig = m._expand_search_query
        m._expand_search_query = lambda q: ["الطيران", "حجز"]
        try:
            data = self._search("سفر")
        finally:
            m._expand_search_query = orig
        self.assertEqual(data["mode"], "text+ai")
        self.assertEqual(data["items"][0]["conversation_id"], self.c_trip)

        def boom(_q):
            raise RuntimeError("provider down")

        m._expand_search_query = boom
        try:
            data = self._search("سفر")
        finally:
            m._expand_search_query = orig
        self.assertEqual(data["items"], [])
        self.assertEqual(data["mode"], "text")

    def test_ai_not_called_when_plain_results_are_enough(self) -> None:
        import app.conversations_api as m

        for n in range(3):
            self._chat(self.ha, self.pa, f"تقرير {n}", f"اكتب تقرير رقم {n}", "حاضر")
        orig = m._expand_search_query
        calls = []
        m._expand_search_query = lambda q: calls.append(q) or []
        try:
            data = self._search("تقرير")
        finally:
            m._expand_search_query = orig
        self.assertEqual(len(data["items"]), 3)
        self.assertEqual(calls, [])  # >= 3 plain hits: no model call is spent
        self.assertEqual(data["mode"], "text")

    def test_empty_query_is_rejected(self) -> None:
        r = self.client.get("/api/v1/conversations/search", params={"q": ""}, headers=self.ha)
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
