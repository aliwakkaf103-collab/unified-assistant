import inspect
import sys
import unittest
from unittest import mock

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import answer_quality as aq  # noqa: E402
from app import phone_nl, quick_answers, telegram_channel  # noqa: E402


class _Resp:
    def __init__(self, content):
        self.content = content


def _fake_router(content=None, capture=None, raises=None):
    class R:
        def generate_with_fallback(self, messages=None, **kw):
            if raises:
                raise raises
            if capture is not None:
                capture.extend(messages or [])
            return _Resp(content), None, None

    return R()


def _patch_router(router):
    return mock.patch("app.skill_foundry_api._get_router", return_value=router), mock.patch(
        "app.skill_foundry_api.free_only_router", side_effect=lambda r: r
    )


class Batch15Synthesis(unittest.TestCase):
    def test_synthesize_answers_with_sources(self):
        cap = []
        p1, p2 = _patch_router(_fake_router(content="The tallest man was Robert Wadlow at 2.72 m. (Source: guinness.com)", capture=cap))
        with p1, p2:
            out = aq.synthesize_answer("who is the tallest man ever", "guinness.com: Robert Wadlow 2.72 m ...", ar=False)
        self.assertIn("Wadlow", out)
        self.assertIn("ONLY the search results", cap[0].content)
        self.assertIn("in English", cap[0].content)
        self.assertIn("<<<QUESTION", cap[1].content)
        self.assertIn("<<<RESULTS", cap[1].content)

    def test_synthesize_arabic_instruction(self):
        cap = []
        p1, p2 = _patch_router(_fake_router(content="جواب. (المصدر: مثال)", capture=cap))
        with p1, p2:
            aq.synthesize_answer("مين هو أطول رجل بالعالم", "نتائج ...", ar=True)
        self.assertIn("Syrian Arabic", cap[0].content)

    def test_synthesize_never_raises_falls_back_to_none(self):
        p1, p2 = _patch_router(_fake_router(raises=RuntimeError("boom")))
        with p1, p2:
            self.assertIsNone(aq.synthesize_answer("q", "results", ar=False))
        self.assertIsNone(aq.synthesize_answer("", "results", ar=False))
        self.assertIsNone(aq.synthesize_answer("q", "", ar=False))

    def test_synthesis_length_cap_is_search_cap(self):
        p1, p2 = _patch_router(_fake_router(content="word. " * 400))
        with p1, p2:
            out = aq.synthesize_answer("q", "results", ar=False)
        self.assertLessEqual(len(out), aq.REPLY_MAX_SEARCH + 20)
        self.assertGreater(aq.REPLY_MAX_SEARCH, aq.REPLY_MAX)

    def test_guard_allows_search_urls_strips_invented(self):
        search = "from guinness.com see https://guinness.com/wadlow for details"
        ans = "Robert Wadlow, 2.72 m. See https://guinness.com/wadlow and https://made-up.example/x"
        out = aq.guard_reply(ans, question="q", grounding_text=search, ar=False, plain=True)
        self.assertIn("https://guinness.com/wadlow", out)
        self.assertNotIn("made-up.example", out)


class Batch15Budget(unittest.TestCase):
    def test_grounding_survives_budget_trim(self):
        system = aq.fit_prompt("A" * 5000 + "\nTRIMMABLE TAIL", "q", budget=200) + "GROUNDING_BLOCK"
        self.assertIn("GROUNDING_BLOCK", system)
        self.assertNotIn("TRIMMABLE TAIL", system)
        src = inspect.getsource(phone_nl._plan_with_gemini)
        self.assertIn("fit_prompt(_SYSTEM + _brain.now_line(), text) + extra_system", src)

    def test_trim_marker_once_and_oldest_history_first(self):
        trimmed = aq.fit_prompt("line\n" * 500 + "END", "q", budget=100)
        self.assertEqual(trimmed.count(aq.TRIM_MARKER), 1)
        hist = aq.trim_history("old1\nold2\nnew3", budget=6)
        self.assertIn("new3", hist)
        self.assertNotIn("old1", hist)

    def test_grounding_limits_are_constants(self):
        self.assertEqual(aq.MEM_LIMIT, 5)
        self.assertEqual(aq.DOC_LIMIT, 2)


class Batch15Recall(unittest.TestCase):
    def test_rank_memories_subject_match_first_then_recency(self):
        mems = [
            {"subject": "favourite coffee", "snippet": "x", "updated_at": "2026-01-01"},
            {"subject": "sister name", "snippet": "y", "updated_at": "2026-03-01"},
            {"subject": "coffee order", "snippet": "z", "updated_at": "2026-02-01"},
        ]
        out = aq.rank_memories(mems, "what coffee does he like")
        self.assertEqual([m["subject"] for m in out], ["coffee order", "favourite coffee", "sister name"])
        self.assertEqual(aq.rank_memories([], "q"), [])


class Batch15Hygiene(unittest.TestCase):
    def test_sanitize_strips_zero_width_and_bidi(self):
        dirty = "hello\u200b\u200f\u202eworld"
        self.assertEqual(aq.sanitize_question(dirty), "hello world")

    def test_truncated_question_gets_ellipsis(self):
        out = aq.sanitize_question("x" * (aq.QUESTION_MAX + 50))
        self.assertTrue(out.endswith("\u2026"))
        # batch 23 item 20: the ellipsis now counts toward the cap (was MAX+1).
        self.assertEqual(len(out), aq.QUESTION_MAX)

    def test_failure_line_new_kinds(self):
        self.assertIn("nothing solid", aq.failure_line("search_empty", False))
        self.assertTrue(aq.failure_line("search_empty", True))
        self.assertTrue(aq.failure_line("empty", False))
        self.assertTrue(aq.failure_line("empty", True))

    def test_is_arabic_majority_rule(self):
        self.assertTrue(telegram_channel.is_arabic("شو هي عاصمة فرنسا"))
        self.assertFalse(telegram_channel.is_arabic("what is the عاصمة of France"))


class Batch15Coverage(unittest.TestCase):
    def test_answer_path_logged_per_layer(self):
        src = inspect.getsource(telegram_channel)
        for layer in ('layer="quick"', 'layer="live"', 'layer="synthesis"', 'layer="model"'):
            self.assertIn(layer, src, layer)

    def test_fixtures_land_on_intended_layer(self):
        def layer(text):
            if quick_answers.route(text):
                return "quick"
            if telegram_channel.wants_lookup(text) and not telegram_channel.wants_web_search(text):
                return "synthesis"
            if telegram_channel.wants_web_search(text):
                return "synthesis"
            return "model"

        fixtures = {
            "what is the capital of France": "model",
            "who is the tallest man ever": "synthesis",
            "search the web for best pizza in damascus": "synthesis",
            "ابحث بالانترنت عن تاريخ سوريا": "synthesis",
            "15% of 200": "quick",
            "usd to syp": "quick",
        }
        for text, want in fixtures.items():
            self.assertEqual(layer(text), want, text)

    def test_followup_prompt_carries_history(self):
        captured = []

        def fake_plan(prompt_text, extra_system=""):
            captured.append(prompt_text)
            return '{"mode": "chat", "say": "Sunny again.", "steps": []}'

        with mock.patch.object(phone_nl, "_plan_with_gemini", side_effect=fake_plan):
            mode, say, steps = phone_nl.run_plan(None, None, "and tomorrow?", "test", history="owner: weather today\nbot: sunny")
        self.assertEqual(mode, "chat")
        self.assertIn("Recent conversation", captured[0])
        self.assertIn("weather today", captured[0])


if __name__ == "__main__":
    unittest.main()
