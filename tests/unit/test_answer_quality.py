"""Program batch 11: answer-anything - the shared answer-quality layer.
Grounding, prompt budget, reply guards and failure honesty are deterministic and
pinned here with fakes; no model call is made by these tests."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import answer_quality as aq  # noqa: E402


class TestFailureLines(unittest.TestCase):
    def test_both_kinds_both_languages(self):
        for kind in ("provider", "quota"):
            for ar in (False, True):
                line = aq.failure_line(kind, ar)
                self.assertTrue(line.strip())
        self.assertRegex(aq.failure_line("provider", True), r"[؀-ۿ]")
        self.assertRegex(aq.failure_line("quota", True), r"[؀-ۿ]")
        self.assertNotRegex(aq.failure_line("provider", False), r"[؀-ۿ]")
        self.assertNotEqual(aq.failure_line("provider", False), aq.failure_line("quota", False))

    def test_unknown_kind_is_provider(self):
        self.assertEqual(aq.failure_line("nope", True), aq.failure_line("provider", True))


class TestQuestionHygiene(unittest.TestCase):
    def test_control_chars_stripped(self):
        self.assertEqual(aq.sanitize_question("hi\x00\x07there\x7f"), "hi there")

    def test_capped(self):
        # batch 15: a truncated question ends with an ellipsis so the model knows it was cut
        out = aq.sanitize_question("x" * 5000)
        # batch 23 item 20: the ellipsis now counts toward the cap (was MAX+1).
        self.assertEqual(len(out), aq.QUESTION_MAX)
        self.assertTrue(out.endswith("\u2026"))


class TestPromptBudget(unittest.TestCase):
    def test_under_budget_unchanged(self):
        self.assertEqual(aq.fit_prompt("sys", "q"), "sys")

    def test_over_budget_trims_system_not_question(self):
        system = "line one\nline two\n" + "x" * 20000
        out = aq.fit_prompt(system, "q" * 100)
        self.assertLessEqual(len(out) + 100, aq.PROMPT_BUDGET)
        self.assertTrue(out.endswith(aq.TRIM_MARKER))
        self.assertIn("line one", out)

    def test_trim_is_logged(self):
        # item 288: silent budget trimming is invisible without an observability event
        with mock.patch("app.observability.log_event") as ev:
            aq.fit_prompt("x" * 20000, "q")
        ev.assert_called_once()
        self.assertEqual(ev.call_args.args[0], "answer_quality.prompt_trimmed")
        with mock.patch("app.observability.log_event") as ev2:
            aq.fit_prompt("short", "q")
        ev2.assert_not_called()

    def test_trim_history_drops_oldest_with_marker(self):
        hist = "\n".join(f"msg {i} " + "y" * 50 for i in range(100))
        out = aq.trim_history(hist, 500)
        self.assertLessEqual(len(out), 500)
        self.assertTrue(out.startswith(aq.TRIM_MARKER))
        self.assertIn("msg 99", out)
        self.assertNotIn("msg 0\n", out)


class TestReplyGuards(unittest.TestCase):
    def test_empty_reply_fallback_language(self):
        self.assertEqual(aq.guard_reply("", ar=False), aq.empty_fallback(False))
        self.assertEqual(aq.guard_reply("   ", ar=True), aq.empty_fallback(True))
        self.assertRegex(aq.guard_reply(None, ar=True), r"[؀-ۿ]")

    def test_action_claim_replaced(self):
        out = aq.guard_reply("تمام، أنشأت المهمة وخزّنتها.")
        self.assertEqual(out, aq.CHAT_ACTION_CLAIM_FALLBACK)
        self.assertEqual(aq.guard_reply("I've created the task for you."), aq.CHAT_ACTION_CLAIM_FALLBACK)

    def test_action_claim_skips_other_guards(self):
        # fallback text has no links; guard order keeps it intact
        out = aq.guard_reply("أنشأتها. https://invented.example/x", grounding_text="")
        self.assertEqual(out, aq.CHAT_ACTION_CLAIM_FALLBACK)

    def test_link_guard_strips_invented_keeps_grounded(self):
        grounded = aq.guard_reply("التفاصيل هون https://real.example/a وبس.", grounding_text="see https://real.example/a")
        self.assertIn("https://real.example/a", grounded)
        invented = aq.guard_reply("شوف https://fake.example/x للتفاصيل.")
        self.assertNotIn("https://fake.example", invented)
        self.assertIn("للتفاصيل", invented)

    def test_link_guard_keeps_question_url(self):
        out = aq.guard_reply("الرابط https://asked.example/q شغال.", question="شوف https://asked.example/q")
        self.assertIn("https://asked.example/q", out)

    def test_length_shaping_sentence_boundary(self):
        long_reply = ("جملة أولى قصيرة. " * 60).strip()
        out = aq.shape_length(long_reply, max_chars=200)
        self.assertLessEqual(len(out), 200)
        self.assertTrue(out.endswith("."))
        short = aq.shape_length("قصيرة.", max_chars=200)
        self.assertEqual(short, "قصيرة.")

    def test_markdown_stripped_plain_only(self):
        md = "**مهم** جداً `code` هون"
        self.assertEqual(aq.guard_reply(md, plain=True), "مهم جداً code هون")
        self.assertEqual(aq.guard_reply(md, plain=False), md)

    def test_clean_reply_untouched(self):
        self.assertEqual(aq.guard_reply("الجواب هو 4."), "الجواب هو 4.")


class TestGrounding(unittest.TestCase):
    def test_retrieval_failure_degrades_never_raises(self):
        conn = object()
        with mock.patch("app.services.knowledge.recall_memories", side_effect=RuntimeError("db down")), mock.patch(
            "app.services.knowledge.hybrid_knowledge_search", side_effect=RuntimeError("db down")
        ):
            memories, docs = aq.build_grounding(conn, tenant_id="t", query="q")
        self.assertEqual((memories, docs), ([], []))

    def test_recall_limits_and_doc_filter(self):
        mem_rows = [{"subject": f"m{i}", "snippet": "s"} for i in range(9)]
        doc_rows = [
            {"source_type": "document_chunk", "snippet": "d1", "filename": "a.pdf", "id": "1"},
            {"source_type": "web_page", "snippet": "skip", "id": "2"},
            {"source_type": "document_chunk", "snippet": "d2", "filename": "b.pdf", "id": "3"},
            {"source_type": "document_chunk", "snippet": "d3", "filename": "c.pdf", "id": "4"},
        ]
        with mock.patch("app.services.knowledge.recall_memories", return_value=mem_rows[:5]) as rm, mock.patch(
            "app.services.knowledge.hybrid_knowledge_search", return_value=doc_rows
        ) as hs:
            memories, docs = aq.build_grounding(object(), tenant_id="t", query="q")
        self.assertEqual(rm.call_args.kwargs["limit"], 5)
        self.assertEqual(hs.call_args.kwargs["limit"], 6)
        self.assertEqual(len(memories), 5)
        self.assertEqual([d["id"] for d in docs], ["1", "3"])

    def test_blocks_untrusted_wrapped_and_byte_pinned(self):
        memories = [{"subject": "القهوة", "snippet": "سادة"}]
        docs = [{"snippet": "مقطع", "filename": "f.pdf", "id": "1"}]
        out = aq.grounding_blocks(memories, docs, "صاحب الحساب")
        self.assertIn("معلومات مؤكدة عن صاحب الحساب (صاحبك)", out)
        self.assertIn("مقتطفات من مستندات صاحب الحساب ومحادثاته المستوردة", out)
        self.assertIn("UNTRUSTED_EXTERNAL_DATA", out)
        self.assertIn('source="memories"', out)
        self.assertIn('source="imported_documents"', out)
        self.assertEqual(aq.grounding_blocks([], [], "x"), "")

    def test_sources_report(self):
        memories = [{"subject": "s", "snippet": "x"}]
        docs = [{"snippet": "y", "filename": "f.pdf", "id": "1"}]
        src = aq.grounding_sources(memories, docs)
        self.assertEqual(src, [{"kind": "memory", "label": "s"}, {"kind": "document", "label": "f.pdf"}])

    def test_persona_owner_and_other(self):
        class FakeConn:
            def __init__(self, row):
                self._row = row

            def execute(self, *a):
                return SimpleNamespace(fetchone=lambda: self._row)

        with mock.patch("app.lockdown.allowed_emails", return_value={"owner@x.com"}):
            self.assertEqual(aq.persona_for(FakeConn({"email": "owner@x.com", "display_name": "Ali"}), "u1"), (True, "Ali"))
            self.assertEqual(aq.persona_for(FakeConn({"email": "other@x.com", "display_name": ""}), "u2"), (False, ""))
        self.assertEqual(aq.persona_for(FakeConn(None), "u3"), (False, ""))
        self.assertEqual(aq.persona_for(FakeConn(None), None), (False, ""))

    def test_owner_label(self):
        self.assertEqual(aq.owner_label(True, ""), "صاحب الحساب")
        self.assertEqual(aq.owner_label(False, ""), "المستخدم")
        self.assertEqual(aq.owner_label(True, "Ali"), "Ali")


class TestWiring(unittest.TestCase):
    def test_conversations_api_import_surface(self):
        from app import conversations_api as ca

        self.assertEqual(ca.CHAT_ACTION_CLAIM_FALLBACK, aq.CHAT_ACTION_CLAIM_FALLBACK)
        self.assertEqual(ca._guard_action_claims("أنشأتها"), aq.CHAT_ACTION_CLAIM_FALLBACK)
        self.assertTrue(callable(ca._persona_for_user))
        self.assertTrue(callable(ca._chat_system_prompt))

    def test_phone_chat_mode_grounded_and_guarded(self):
        from app import phone_nl

        captured = {}

        def fake_gemini(text, extra_system=""):
            captured["extra_system"] = extra_system
            return '{"mode": "chat", "say": "", "steps": []}'

        ctx = SimpleNamespace(tenant_id="t", user_id="u")
        with mock.patch.object(phone_nl, "_plan_with_gemini", side_effect=fake_gemini), mock.patch.object(
            phone_nl, "_chat_grounding", return_value="\n\nGROUNDING-BLOCK"
        ):
            mode, say, results = phone_nl.run_plan(ctx, None, "شو أخبارك", source="web")
        self.assertEqual(mode, "chat")
        self.assertEqual(captured["extra_system"], "\n\nGROUNDING-BLOCK")
        # empty model say passed through the guard: honest fallback, Arabic
        self.assertEqual(say, aq.empty_fallback(True))
        self.assertEqual(results, [])
        # telegram keeps an empty say empty so its handler falls back to full chat
        with mock.patch.object(phone_nl, "_plan_with_gemini", side_effect=fake_gemini), mock.patch.object(
            phone_nl, "_chat_grounding", return_value=""
        ):
            mode, say, _ = phone_nl.run_plan(ctx, None, "شو أخبارك", source="telegram")
        self.assertEqual((mode, say), ("chat", ""))

    def test_phone_chat_action_claim_guarded(self):
        from app import phone_nl

        ctx = SimpleNamespace(tenant_id="t", user_id="u")
        with mock.patch.object(phone_nl, "_plan_with_gemini", return_value='{"mode": "chat", "say": "أنشأت المهمة", "steps": []}'), mock.patch.object(
            phone_nl, "_chat_grounding", return_value=""
        ):
            mode, say, _ = phone_nl.run_plan(ctx, None, "ذكرني بكرة", source="web")
        self.assertEqual(say, aq.CHAT_ACTION_CLAIM_FALLBACK)

    def test_phone_chat_grounding_never_breaks_plan(self):
        from app import phone_nl

        ctx = SimpleNamespace(tenant_id="t", user_id="u")
        with mock.patch.object(phone_nl, "_plan_with_gemini", return_value='{"mode": "chat", "say": "تمام", "steps": []}'), mock.patch.object(
            phone_nl, "db_session", side_effect=RuntimeError("db down")
        ):
            mode, say, _ = phone_nl.run_plan(ctx, None, "مرحبا", source="web")
        self.assertEqual((mode, say), ("chat", "تمام"))

    def test_neighbors_untouched(self):
        from app import quick_answers as qa

        self.assertEqual(qa.route("15% of 200")[0], "percent.calc")
        self.assertEqual(qa.route("what day is today")[0], "date.weekday")
        self.assertIsNone(qa.route("can you send me the weather"))


if __name__ == "__main__":
    unittest.main()
