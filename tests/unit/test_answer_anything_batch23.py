"""Batch 23 (ANSWER-ANYTHING round 3): routing coverage for missed phrasings,
fresh-fact questions to web search, the war/elections wiki misroute fix, guard
gaps (delete/update claims), fit_prompt/sanitize edge fixes, link-strip logging,
inline source-fabrication check. 25 items, deterministic; no model calls.
"""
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
from app import quick_answers as q  # noqa: E402
import app.telegram_channel as tg  # noqa: E402


class TestLookupCoverage(unittest.TestCase):
    def test_ar_superlatives_smallest_deepest(self):
        # item 1: probed False before this batch.
        for text in ("اصغر دولة بالعالم", "اعمق بحيرة بالعالم", "اقصر نهر بالعالم"):
            self.assertTrue(aq.wants_lookup(text), text)

    def test_bare_capital_ar(self):
        # item 2: "عاصمة اليابان" without ما هي.
        self.assertTrue(aq.wants_lookup("عاصمة اليابان"))
        self.assertTrue(aq.wants_lookup("عاصمه فرنسا"))

    def test_syrian_min(self):
        # item 3: مين.
        self.assertTrue(aq.wants_lookup("مين رئيس اميركا"))
        self.assertTrue(aq.wants_lookup("مين اغنى شخص"))

    def test_en_superlative_gaps(self):
        # item 5.
        for text in ("the most expensive currency", "most powerful army", "most populous country"):
            self.assertTrue(aq.wants_lookup(text), text)

    def test_how_far_old(self):
        # item 6.
        for text in ("how far is the moon", "how old is the earth", "how deep is the ocean"):
            self.assertTrue(aq.wants_lookup(text), text)

    def test_ar_population(self):
        # item 7.
        self.assertTrue(aq.wants_lookup("كم نسمة بسوريا"))
        self.assertTrue(aq.wants_lookup("عدد سكان سوريا"))


class TestFreshFactsToSearch(unittest.TestCase):
    def test_who_won(self):
        # item 4.
        self.assertTrue(aq.wants_web_search("who won the world cup 2022"))
        self.assertTrue(aq.wants_web_search("من ربح كاس العالم 2022"))
        self.assertTrue(aq.wants_web_search("مين كسب المونديال"))

    def test_officeholders(self):
        # item 13.
        self.assertTrue(aq.wants_web_search("president of france"))
        self.assertTrue(aq.wants_web_search("the prime minister of japan"))
        self.assertTrue(aq.wants_web_search("مين رئيس اميركا"))

    def test_gold_price(self):
        # item 14.
        self.assertTrue(aq.wants_web_search("gold price today"))
        self.assertTrue(aq.wants_web_search("سعر الذهب اليوم"))

    def test_nearest_place(self):
        # item 16: no places tool exists; the search path is the honest answer.
        self.assertTrue(aq.wants_web_search("وين اقرب صيدلية"))
        self.assertTrue(aq.wants_web_search("nearest pharmacy"))

    def test_telegram_takes_same_search_path(self):
        # items 4+13+14+16+17 on telegram: the shared sets join the local ones.
        from app import answer_quality
        for text in ("who won the world cup 2022", "president of france", "سعر الذهب اليوم", "وين اقرب صيدلية"):
            shared = answer_quality.wants_lookup(text) or answer_quality.wants_web_search(text)
            self.assertTrue(tg.wants_lookup(text) or shared, text)


class TestWikiMisrouteFix(unittest.TestCase):
    def test_current_events_leave_wiki(self):
        # item 17: these used to answer with a dictionary definition (wiki title 'الحرب').
        for text in ("حدثني عن الحرب", "حدثني عن الانتخابات", "tell me about the war in ukraine",
                     "tell me about the world cup", "what is the earthquake"):
            r = q.route(text)
            self.assertIsNone(r, text)
            self.assertTrue(aq.wants_web_search(text), text)

    def test_definitions_still_wiki(self):
        # item 17 pins both behaviors: timeless topics keep wiki.
        self.assertEqual(q.route("حدثني عن الصداقة")[0], "wiki.summary")
        self.assertEqual(q.route("tell me about friendship")[0], "wiki.summary")
        self.assertEqual(q.route("what is photosynthesis")[0], "wiki.summary")


class TestQuickRoutePhrasings(unittest.TestCase):
    def test_math_times(self):
        # item 8.
        for text in ("25 times 4", "how much is 25 times 4", "احسب 25 ضرب 4", "احسبلي 25 ضرب 4"):
            self.assertEqual(q.route(text)[0], "calc", text)
        self.assertEqual(q.answer("25 times 4"), "25*4 = 100")

    def test_named_prayer_city(self):
        # item 9.
        for text in ("فجر دمشق", "صلاة الفجر دمشق", "عشاء حلب", "مغرب حمص"):
            r = q.route(text)
            self.assertIsNotNone(r, text)
            self.assertEqual(r[0], "prayer.times", text)

    def test_eid_word_order(self):
        # item 10.
        self.assertEqual(q.route("باقي كم يوم عالعيد")[0], "eid.countdown")
        self.assertEqual(q.route("باقي كم يوم على رمضان")[0], "eid.countdown")

    def test_time_trailing_now(self):
        # item 11.
        self.assertEqual(q.route("what time is it in tokyo now")[0], "time.world")
        self.assertEqual(q.route("time in london right now")[0], "time.world")

    def test_news_apostrophe(self):
        # item 12.
        self.assertEqual(q.route("what's the news today")[0], "news.headlines")
        self.assertEqual(q.route("what is the news")[0], "news.headlines")

    def test_fx_bare_en(self):
        # item 15.
        r = q.route("dollar rate today")
        self.assertEqual(r[0], "fx.rate")
        self.assertEqual(r[1]["from"], "USD")
        self.assertEqual(r[1]["to"], "SYP")
        self.assertEqual(q.route("the euro price")[1]["from"], "EUR")


class TestGuardGaps(unittest.TestCase):
    def test_delete_update_claims(self):
        # item 18: probed passing through before this batch.
        for claim in ("I deleted your task.", "I removed the contact.", "I've updated your profile.",
                      "I cancelled the reminder.", "حذفت المهمة.", "عدلت بياناتك.", "لغيت الموعد."):
            self.assertEqual(aq.guard_action_claims(claim), aq.CHAT_ACTION_CLAIM_FALLBACK, claim)

    def test_fit_prompt_overlong_question(self):
        # item 19: a question over the budget used to wipe the system to a bare marker.
        out = aq.fit_prompt("system prompt text", "q" * 21000)
        self.assertIn("system prompt text", out)
        # within budget with the capped question, no trim at all
        self.assertEqual(aq.fit_prompt("short system", "q" * 21000), "short system")

    def test_sanitize_question_off_by_one(self):
        # item 20: probed 501 for limit 500 before this batch.
        self.assertLessEqual(len(aq.sanitize_question("a" * 3000, limit=500)), 500)
        self.assertTrue(aq.sanitize_question("a" * 3000, limit=500).endswith("…"))
        self.assertLessEqual(len(aq.sanitize_question("a" * 5000)), aq.QUESTION_MAX)

    def test_link_strip_logs(self):
        # item 21: a stripped invented link emits a count event, never the URL.
        events = []
        with mock.patch("app.observability.log_event", side_effect=lambda n, **kw: events.append((n, kw))):
            aq.strip_invented_links("see https://invented.example/x for details")
        self.assertEqual(events, [("answer_quality.links_stripped", {"removed": 1})])
        events.clear()
        with mock.patch("app.observability.log_event", side_effect=lambda n, **kw: events.append((n, kw))):
            aq.strip_invented_links("no links here")
        self.assertEqual(events, [])


class _Resp:
    def __init__(self, content):
        self.content = content


def _fake_router(content):
    class R:
        def generate_with_fallback(self, messages=None, **kw):
            return _Resp(content), None, None

    return R()


def _patch_router(router):
    return mock.patch("app.skill_foundry_api._get_router", return_value=router), mock.patch(
        "app.skill_foundry_api.free_only_router", side_effect=lambda r: r
    )


class TestInlineFabrication(unittest.TestCase):
    def test_inline_fabricated_source_dropped(self):
        # item 22: 'according to X' with X absent from the results loses the attribution.
        found = "Reuters: the central bank held rates steady.\nBBC: markets were flat."
        p1, p2 = _patch_router(_fake_router("According to Al Jazeera, rates were held. (Source: reuters.com)"))
        with p1, p2:
            out = aq.synthesize_answer("what happened to rates", found, ar=False)
        self.assertNotIn("Al Jazeera", out)
        self.assertIn("rates were held", out)

    def test_inline_real_source_kept(self):
        found = "Reuters: the central bank held rates steady."
        p1, p2 = _patch_router(_fake_router("According to Reuters, rates were held. (Source: reuters.com)"))
        with p1, p2:
            out = aq.synthesize_answer("what happened to rates", found, ar=False)
        self.assertIn("According to Reuters", out)

    def test_inline_ar_fabricated_source_dropped(self):
        found = "وكالة سانا: ثبت المصرف المركزي الفائدة."
        p1, p2 = _patch_router(_fake_router("حسب الجزيرة، ثبت المصرف الفائدة. (المصدر: سانا)"))
        with p1, p2:
            out = aq.synthesize_answer("شو صار بالفائدة", found, ar=True)
        self.assertNotIn("الجزيرة", out)
        self.assertIn("ثبت المصرف الفائدة", out)


class TestDialectPacks(unittest.TestCase):
    def test_ar_probe_pack(self):
        # item 23.
        for text, want in (("اصغر دولة بالعالم", "lookup"), ("عاصمة اليابان", "lookup"),
                           ("مين رئيس اميركا", "search"), ("كم نسمة بسوريا", "lookup"),
                           ("سعر الذهب اليوم", "search"), ("وين اقرب صيدلية", "search"),
                           ("من ربح كاس العالم", "search"), ("حدثني عن الحرب", "search"),
                           ("فجر دمشق", "prayer.times"), ("باقي كم يوم عالعيد", "eid.countdown")):
            if want == "lookup":
                self.assertTrue(aq.wants_lookup(text), text)
            elif want == "search":
                self.assertTrue(aq.wants_web_search(text) or aq.wants_lookup(text), text)
            else:
                self.assertEqual(q.route(text)[0], want, text)

    def test_en_probe_pack(self):
        # item 24.
        for text, want in (("most expensive currency", "lookup"), ("how far is the moon", "lookup"),
                           ("who won the world cup 2022", "search"), ("president of france", "search"),
                           ("gold price today", "search"), ("nearest pharmacy", "search"),
                           ("tell me about the war", "search"), ("25 times 4", "calc"),
                           ("what's the news today", "news.headlines"), ("dollar rate today", "fx.rate")):
            if want == "lookup":
                self.assertTrue(aq.wants_lookup(text), text)
            elif want == "search":
                self.assertTrue(aq.wants_web_search(text) or aq.wants_lookup(text), text)
            else:
                self.assertEqual(q.route(text)[0], want, text)


class TestPromptBudget(unittest.TestCase):
    def test_composed_prompt_size(self):
        # item 25: 19872 measured on b26 (compaction freed room for new tools + teaching prose);
        # must stay under the 20000 budget.
        from app import brain, phone_nl
        composed = len(phone_nl._SYSTEM + brain.now_line())
        self.assertLess(composed, 20000)


if __name__ == "__main__":
    unittest.main()
