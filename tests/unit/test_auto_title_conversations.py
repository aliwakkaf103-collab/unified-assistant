"""Auto-titles for conversations: default-only overwrite guard, Arabic/3-word cleanup, error fallback, API flow."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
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
from app.auto_title import clean_title, is_default_title, maybe_autotitle  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402


CID = "11111111-1111-4111-8111-111111111111"


class TestCleanTitle(unittest.TestCase):
    def test_arabic_title_kept_and_trimmed(self) -> None:
        self.assertEqual(clean_title("خطة التسويق الشهرية الجديدة للمنتج"), "خطة التسويق الشهرية")

    def test_quotes_period_and_prefix_removed(self) -> None:
        self.assertEqual(clean_title('"Budget review."'), "Budget review")
        self.assertEqual(clean_title("«ميزانية المشروع».\nشرح زائد"), "ميزانية المشروع")
        self.assertEqual(clean_title("Title: **Trip planning**"), "Trip planning")
        self.assertEqual(clean_title("عنوان المحادثة؟"), "عنوان المحادثة")

    def test_empty_garbage_returns_empty(self) -> None:
        for raw in ("", "   ", '""', "...", None):
            self.assertEqual(clean_title(raw), "")

    def test_default_detection(self) -> None:
        self.assertTrue(is_default_title(""))
        self.assertTrue(is_default_title(" محادثة جديدة "))
        self.assertFalse(is_default_title("خطتي"))


class _Conn:
    """Tiny sqlite adapter with the row-dict access the app's connection exposes."""

    def __init__(self, title: str, messages: int = 10) -> None:
        self.c = sqlite3.connect(":memory:")
        self.c.row_factory = sqlite3.Row
        self.c.execute("CREATE TABLE conversations (id TEXT, tenant_id TEXT, title TEXT, updated_at TEXT)")
        self.c.execute("CREATE TABLE messages (tenant_id TEXT, conversation_id TEXT, sequence_no INT, sender_type TEXT, content TEXT, attachments TEXT)")
        self.c.execute(
            "CREATE TABLE audit_events (id TEXT, tenant_id TEXT, actor_type TEXT, actor_id TEXT, action TEXT, resource_type TEXT,"
            " resource_id TEXT, outcome TEXT, correlation_id TEXT, trace_id TEXT, metadata TEXT, occurred_at TEXT,"
            " chain_seq INTEGER, prev_hash TEXT, entry_hash TEXT, chain_ts TEXT)"
        )
        self.c.execute("CREATE TABLE audit_chain_heads (tenant_id TEXT PRIMARY KEY, last_seq INTEGER NOT NULL DEFAULT 0, last_hash TEXT NOT NULL DEFAULT '')")
        self.c.execute("INSERT INTO conversations VALUES ('11111111-1111-4111-8111-111111111111','t1',?,'x')", (title,))
        self.add(messages)

    def add(self, n: int) -> None:
        start = self.c.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        for i in range(start, start + n):
            self.c.execute(
                "INSERT INTO messages VALUES ('t1','11111111-1111-4111-8111-111111111111',?,?,?,NULL)", (i + 1, "user" if i % 2 == 0 else "agent", f"رسالة {i + 1}")
            )

    def execute(self, sql, params=()):
        return self.c.execute(sql, params)

    def title(self) -> str:
        return self.c.execute("SELECT title FROM conversations").fetchone()["title"]


class TestMaybeAutotitle(unittest.TestCase):
    def test_default_title_is_replaced_with_arabic_title_at_ten_messages(self) -> None:
        conn = _Conn("محادثة جديدة", messages=10)
        got = maybe_autotitle(conn, "t1", CID, lambda _m: "«خطة التسويق».")
        self.assertEqual(got, "خطة التسويق")
        self.assertEqual(conn.title(), "خطة التسويق")

    def test_greeting_only_conversation_waits_for_five_messages(self) -> None:
        conn = _Conn("محادثة جديدة", messages=2)
        called = []
        self.assertIsNone(maybe_autotitle(conn, "t1", CID, lambda m: called.append(1) or "تحية"))
        self.assertEqual(called, [])
        self.assertEqual(conn.title(), "محادثة جديدة")
        conn.add(3)
        self.assertEqual(maybe_autotitle(conn, "t1", CID, lambda m: "خطة السفر"), "خطة السفر")

    def test_four_messages_stay_untitled_five_trigger_the_title(self) -> None:
        conn = _Conn("محادثة جديدة", messages=4)
        called = []
        self.assertIsNone(maybe_autotitle(conn, "t1", CID, lambda m: called.append(1) or "عنوان"))
        self.assertEqual(called, [])
        conn.add(1)
        self.assertEqual(maybe_autotitle(conn, "t1", CID, lambda m: "خطة السفر"), "خطة السفر")

    def test_title_prompt_uses_first_ten_messages(self) -> None:
        conn = _Conn("", messages=14)
        seen = []
        maybe_autotitle(conn, "t1", CID, lambda m: seen.append(m[1][1]) or "عنوان")
        self.assertIn("رسالة 1", seen[0])
        self.assertIn("رسالة 10", seen[0])
        self.assertNotIn("رسالة 11", seen[0])

    def test_user_title_is_never_overwritten(self) -> None:
        conn = _Conn("اجتماع الأحد", messages=40)
        called = []
        got = maybe_autotitle(conn, "t1", CID, lambda m: called.append(m) or "عنوان آخر")
        self.assertIsNone(got)
        self.assertEqual(conn.title(), "اجتماع الأحد")
        self.assertEqual(called, [])  # no model call is spent either

    def test_manual_rename_during_generation_wins(self) -> None:
        conn = _Conn("")

        def gen(_m):
            conn.execute("UPDATE conversations SET title = 'يدوي'")
            return "عنوان آلي"

        self.assertIsNone(maybe_autotitle(conn, "t1", CID, gen))
        self.assertEqual(conn.title(), "يدوي")

    def test_provider_error_keeps_default_and_does_not_raise(self) -> None:
        conn = _Conn("محادثة جديدة")

        def boom(_m):
            raise RuntimeError("provider down")

        self.assertIsNone(maybe_autotitle(conn, "t1", CID, boom))
        self.assertEqual(conn.title(), "محادثة جديدة")

    def test_empty_model_output_keeps_default(self) -> None:
        conn = _Conn("")
        self.assertIsNone(maybe_autotitle(conn, "t1", CID, lambda _m: '""'))
        self.assertEqual(conn.title(), "")

    def test_no_retry_after_window(self) -> None:
        conn = _Conn("", messages=30)
        called = []
        self.assertIsNone(maybe_autotitle(conn, "t1", CID, lambda m: called.append(1) or "عنوان"))
        self.assertEqual(called, [])

    def test_refresh_only_when_topic_changes_and_title_is_auto(self) -> None:
        conn = _Conn("", messages=10)
        self.assertEqual(maybe_autotitle(conn, "t1", CID, lambda m: "خطة السفر"), "خطة السفر")
        conn.add(10)  # 20 messages: too early to refresh (needs +20)
        called = []
        self.assertIsNone(maybe_autotitle(conn, "t1", CID, lambda m: called.append(1) or "غير"))
        self.assertEqual(called, [])
        conn.add(10)  # 30 messages: refresh checked, model repeats the title -> unchanged
        prompts = []
        self.assertIsNone(maybe_autotitle(conn, "t1", CID, lambda m: prompts.append(m) or "خطة السفر"))
        self.assertEqual(conn.title(), "خطة السفر")
        self.assertIn("Current title: خطة السفر", prompts[0][1][1])
        conn.add(10)  # 40: baseline moved, too early again
        self.assertIsNone(maybe_autotitle(conn, "t1", CID, lambda m: "x"))
        conn.add(10)  # 50: topic changed
        self.assertEqual(maybe_autotitle(conn, "t1", CID, lambda m: "ميزانية الشركة"), "ميزانية الشركة")
        self.assertEqual(conn.title(), "ميزانية الشركة")

    def test_renamed_auto_title_is_not_refreshed(self) -> None:
        conn = _Conn("", messages=10)
        maybe_autotitle(conn, "t1", CID, lambda m: "خطة السفر")
        conn.execute("UPDATE conversations SET title = 'اسمي'")
        conn.add(40)
        called = []
        self.assertIsNone(maybe_autotitle(conn, "t1", CID, lambda m: called.append(1) or "آخر"))
        self.assertEqual(called, [])
        self.assertEqual(conn.title(), "اسمي")


class TestAutoTitleApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "auto-title"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": f"{slug}@example.test", "password": "Strong-Chat-Password-2026!", "display_name": "T", "tenant_name": "T WS", "tenant_slug": slug},
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-Chat-Password-2026!"})
        assert login.status_code == 200, login.text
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

    def _create(self, **extra) -> dict:
        r = self.client.post("/api/v1/conversations", json={"project_id": self.project_id, **extra}, headers=self.headers)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]

    def _titles(self) -> dict:
        items = self.client.get("/api/v1/conversations", headers=self.headers).json()["data"]["items"]
        return {i["id"]: i["title"] for i in items}

    def _send(self, conv_id: str, text: str, title_fn):
        import app.conversations_api as m

        orig_title, orig_reply = m._generate_title_text, m._generate_chat_reply
        m._generate_title_text = title_fn
        m._generate_chat_reply = lambda *a, **k: ("رد تجريبي", [])
        try:
            return self.client.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": text}, headers=self.headers)
        finally:
            m._generate_title_text, m._generate_chat_reply = orig_title, orig_reply

    def test_provider_reply_visible_but_not_in_followup_model_context(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from app import conversations_api as m, crossref_lookup
        from app.verified_source_reply import KIND, PLACEHOLDER

        convo = self._create()["id"]
        url = f"/api/v1/conversations/{convo}/messages"
        specimen = "Synthetic catalog metadata"
        with patch.dict(os.environ, {"A30_PUBLIC_PROVIDER_LOOKUPS": "true", "A30_PUBLIC_PROVIDER_ALLOWLIST": "crossref"}), patch.object(crossref_lookup, "answer", return_value=specimen), patch.object(m, "_extract_memory_candidates") as memory:
            first = self.client.post(url, json={"content": "DOI 10.1038/nature12373"}, headers=self.headers)
            self.assertEqual(first.status_code, 202, first.text)
            self.assertEqual(first.json()["data"]["reply_content"], specimen)
            self.assertEqual(first.json()["data"]["reply_sources"][0]["kind"], KIND)
            memory.assert_not_called()
        history = []
        def generate(*args, **kwargs):
            history.extend(x.content for x in kwargs["messages"])
            return SimpleNamespace(content="A local test answer."), None, None
        with patch.object(m, "_get_chat_router", return_value=object()), patch.object(m, "tracked_generate", side_effect=generate), patch.object(m, "maybe_autotitle"), patch.object(m, "_extract_memory_candidates", return_value=[]), patch.object(m.answer_quality, "build_grounding", return_value=([], [])):
            second = self.client.post(url, json={"content": "Draft an outline for my term paper"}, headers=self.headers)
        self.assertEqual(second.status_code, 202, second.text)
        self.assertIn(PLACEHOLDER, history)
        self.assertNotIn(specimen, " ".join(history))

    def test_arabic_provider_reply_keeps_provenance_when_localized(self):
        from unittest.mock import patch
        from app import conversations_api as m, crossref_lookup
        from app.verified_source_reply import KIND

        ident = self._create()["id"]
        url = f"/api/v1/conversations/{ident}/messages"
        with (patch.dict(os.environ, {"A30_PUBLIC_PROVIDER_LOOKUPS": "true", "A30_PUBLIC_PROVIDER_ALLOWLIST": "crossref"}),
              patch.object(crossref_lookup, "answer", return_value="A synthetic catalog field"),
              patch("app.telegram_channel.localize_reply", side_effect=lambda text, ar: str(text) + (" محلي" if ar else "")),
              patch.object(m, "_extract_memory_candidates") as memory):
            response = self.client.post(url, json={"content": "مرجع DOI 10.1038/nature12373"}, headers=self.headers)
        self.assertEqual(response.status_code, 202, response.text)
        data = response.json()["data"]
        self.assertEqual(data["reply_content"], "A synthetic catalog field محلي")
        self.assertEqual(data["reply_sources"][0]["kind"], KIND)
        self.assertEqual(data["reply_sources"][0]["label"], "Crossref")
        memory.assert_not_called()

    def _fill(self, conv_id: str, n_exchanges: int, title_fn):
        last = None
        for i in range(n_exchanges):
            last = self._send(conv_id, f"سؤال {i}", title_fn)
            self.assertEqual(last.status_code, 202, last.text)
        return last

    def test_create_without_title_uses_default_and_title_comes_after_five_messages(self) -> None:
        conv = self._create()
        self.assertEqual(conv["title"], "محادثة جديدة")
        calls = []
        # 2 exchanges = 4 messages: still the neutral placeholder, no model call
        self._fill(conv["id"], 2, lambda _p: calls.append(1) or "تحية")
        self.assertEqual(calls, [])
        self.assertEqual(self._titles()[conv["id"]], "محادثة جديدة")
        posted = self._send(conv["id"], "ساعدني بخطة السفر لإسطنبول", lambda _p: "رحلة إسطنبول")  # 6 messages
        self.assertEqual(posted.status_code, 202, posted.text)
        self.assertEqual(posted.json()["data"]["conversation_title"], "رحلة إسطنبول")
        self.assertEqual(self._titles()[conv["id"]], "رحلة إسطنبول")

    def test_typed_title_is_kept(self) -> None:
        conv = self._create(title="عنواني")
        posted = self._fill(conv["id"], 6, lambda _p: "عنوان آلي")
        self.assertNotIn("conversation_title", posted.json()["data"])
        self.assertEqual(self._titles()[conv["id"]], "عنواني")

    def test_title_error_does_not_break_message(self) -> None:
        conv = self._create()

        def boom(_p):
            raise RuntimeError("down")

        posted = self._fill(conv["id"], 5, boom)
        self.assertEqual(posted.json()["data"]["reply_status"], "sent")
        self.assertEqual(self._titles()[conv["id"]], "محادثة جديدة")
        # a later reply retries and succeeds
        self._send(conv["id"], "سؤال ثاني", lambda _p: "عنوان جديد")
        self.assertEqual(self._titles()[conv["id"]], "عنوان جديد")

    def test_manual_rename(self) -> None:
        conv = self._create()
        r = self.client.patch(f"/api/v1/conversations/{conv['id']}", json={"title": "  اسمي  "}, headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self._titles()[conv["id"]], "اسمي")
        self.assertEqual(self.client.patch(f"/api/v1/conversations/{__import__('uuid').uuid4()}", json={"title": "x"}, headers=self.headers).status_code, 404)
        self.assertEqual(self.client.patch(f"/api/v1/conversations/{conv['id']}", json={"title": "   "}, headers=self.headers).status_code, 400)
        # a renamed conversation is not auto-titled afterwards
        self._fill(conv["id"], 6, lambda _p: "Auto")
        self.assertEqual(self._titles()[conv["id"]], "اسمي")


if __name__ == "__main__":
    unittest.main()

    def test_audit_metadata_stores_title_hash_not_the_title(self) -> None:
        # B057: the audit log is append-only and owner-exportable, so user content
        # (the generated title) must not be written into it - only its digest.
        conn = _Conn("", messages=10)
        self.assertEqual(maybe_autotitle(conn, "t1", CID, lambda m: "خطة السفر"), "خطة السفر")
        row = conn.execute("SELECT metadata FROM audit_events WHERE action='conversation.autotitled'").fetchone()
        self.assertIsNotNone(row)
        meta = json.loads(row["metadata"])
        self.assertNotIn("title", meta)
        self.assertNotIn("خطة السفر", row["metadata"])
        self.assertEqual(meta["title_hash"], hashlib.sha256("خطة السفر".encode("utf-8")).hexdigest())
        self.assertEqual(meta["messages"], 10)


def test_external_provider_text_omitted_from_autotitle():
    from app.verified_source_reply import KIND, PLACEHOLDER
    import json

    conn = _Conn('', messages=6)
    conn.execute('UPDATE messages SET content=?, attachments=? WHERE sequence_no=2',
                 ('Provider supplied specimen', json.dumps([{'type':'grounding_source','kind':KIND,'label':'Crossref'}])))
    seen = []
    assert maybe_autotitle(conn, 't1', CID, lambda prompt: seen.append(prompt) or 'خطة بحث') == 'خطة بحث'
    assert PLACEHOLDER in seen[0][1][1]
    assert 'Provider supplied specimen' not in seen[0][1][1]
