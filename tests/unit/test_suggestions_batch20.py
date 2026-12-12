"""Batch 20 (MY-SUGGESTIONS round 2): failure honesty, coverage 5 -> 23 mapped tools,
observability, suppression, repeat guard, length caps. Deterministic, no model calls.
"""
import sys
import unittest

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import quick_answers, suggestions  # noqa: E402


class TestFailureHonesty(unittest.TestCase):
    def test_missed_en_failure_shapes_now_blocked(self):
        # item 1: probed on b19 tip - each of these wrongly got an offer appended.
        for line in (
            "I'm searching too fast, wait a minute and ask again.",
            "use a 2-letter country code like US or DE",
            "year must be between 1975 and 2075",
            "No more public holidays listed for US this year",
            "that number is not valid",
        ):
            self.assertEqual(suggestions.for_answer("weather.now", line, ar=False), "", line)

    def test_ar_failure_shapes_blocked(self):
        # item 2: AR failure lines reach for_answer on the telegram action path
        # (humanize_tool_errors localizes before for_answer runs). Probed missed on b19.
        for line in ("عم أبحث بسرعة كتير، استنى دقيقة واسألني مرة تانية.", "الرقم غير صالح", "ما في عطل رسمية تانية مدرجة لـ US هالسنة"):
            self.assertEqual(suggestions.for_answer("weather.now", line, ar=True), "", line)

    def test_success_still_gets_offer(self):
        self.assertTrue(suggestions.for_answer("weather.now", "Damascus: 18C, clear", ar=False))


class TestCoverage(unittest.TestCase):
    def test_new_mappings_present(self):
        # items 8-24 (+tip.calc, the item-4 example): exact approved wording.
        expected = {
            "weather.forecast": ("Want the whole 7-day outlook?", "بدك توقع الـ ٧ أيام كامل؟"),
            "prayer.times": ("Want the qibla direction too?", "بدك اتجاه القبلة كمان؟"),
            "sun.times": ("Want today's weather too?", "بدك طقس اليوم كمان؟"),
            "holiday.next": ("Want the full year's list?", "بدك قائمة عطل السنة كلها؟"),
            "hijri.today": ("Want the countdown to Eid?", "بدك العد التنازلي للعيد؟"),
            "time.until": ("Want a reminder when it arrives?", "بدك تذكير لما يوصل؟"),
            "pomodoro.plan": ("Want a reminder when each block ends?", "بدك تذكير بنهاية كل فترة؟"),
            "water.intake": ("Want a daily reminder?", "بدك تذكير يومي؟"),
            "ideal.weight": ("Want your protein goal too?", "بدك هدف البروتين كمان؟"),
            "onerm.calc": ("Want your heart-rate zones too?", "بدك مناطق نبض القلب كمان؟"),
            "time.world": ("Want the time in another city?", "بدك الوقت بمدينة تانية؟"),
            "unit.convert": ("Want another unit or value?", "بدك تحول وحدة أو قيمة تانية؟"),
            "crypto.price": ("Want it in another currency?", "بدك ياه بعملة تانية؟"),
            "news.headlines": ("Want me to search for more on one of them?", "بدك ابحثلك عن تفاصيل زيادة عن واحدة منهن؟"),
            "wiki.summary": ("Want the latest news on it too?", "بدك آخر الأخبار عنه كمان؟"),
            "epoch.convert": ("Want the other direction too?", "بدك التحويل بالاتجاه التاني؟"),
            "digit.convert": ("Want it in Arabic words too?", "بدك ياه تفقيط بالعربي كمان؟"),
            "tip.calc": ("Want it split per person?", "بدك تقسمها عالأشخاص؟"),
        }
        for tool, pair in expected.items():
            self.assertEqual(suggestions.SUGGEST_AFTER.get(tool), pair, tool)

    def test_offer_length_cap(self):
        # item 6: every offer in the map stays within the cap.
        for tool, pair in suggestions.SUGGEST_AFTER.items():
            for offer in pair:
                self.assertLessEqual(len(offer), suggestions.OFFER_MAX, (tool, offer))

    def test_offer_dropped_whole_when_answer_at_cap(self):
        # item 6: a full-length answer gets no offer rather than a severed one.
        out = "x" * 700
        self.assertEqual(suggestions.for_answer("weather.now", out, ar=False), "")
        self.assertTrue(suggestions.for_answer("weather.now", "x" * 600, ar=False))


class TestSuppression(unittest.TestCase):
    def test_already_satisfied_offer_suppressed(self):
        # item 4: tip already split per person - don't offer the split.
        out = "tip 15% of 100 = 15; total 115; per person (2): 57.5"
        self.assertEqual(suggestions.for_answer("tip.calc", out, ar=False), "")
        unsplit = "tip 15% of 100 = 15; total 115"
        self.assertEqual(suggestions.for_answer("tip.calc", unsplit, ar=False), "Want it split per person?")

    def test_repeat_suppression(self):
        # item 5: the identical offer twice in a row is dropped.
        offer = suggestions.suggestion_for("weather.now", ar=False)
        self.assertEqual(suggestions.for_answer("weather.now", "18C clear", ar=False, last_offer=offer), "")
        other = suggestions.suggestion_for("weather.now", ar=True)
        self.assertEqual(suggestions.for_answer("weather.now", "18C clear", ar=False, last_offer=other), offer)

    def test_last_offer_of_roundtrip(self):
        msg = "Damascus: 18C, clear\n" + suggestions.suggestion_for("weather.now", ar=False)
        self.assertEqual(suggestions.last_offer_of(msg), suggestions.suggestion_for("weather.now", ar=False))
        self.assertEqual(suggestions.last_offer_of("plain answer"), "")
        self.assertEqual(suggestions.last_offer_of(""), "")


class TestDrift(unittest.TestCase):
    def test_every_key_is_a_real_tool(self):
        # item 25: every mapped tool routes in quick_answers or the chat_actions registry.
        from app import chat_actions

        registry = set(quick_answers._TOOLS) | set(chat_actions.TOOLS) | set(chat_actions.API_OPS)
        for tool in suggestions.SUGGEST_AFTER:
            self.assertIn(tool, registry, tool)

    def test_every_target_is_a_real_capability(self):
        # item 25: every offer's target names a real tool or op somewhere.
        import inspect

        from app import chat_actions, live_tools

        registry = set(quick_answers._TOOLS) | set(chat_actions.TOOLS) | set(chat_actions.API_OPS)
        registry |= {n.replace("_", ".") for n, f in inspect.getmembers(live_tools, inspect.isfunction)}
        registry.add("web.search")
        for tool, target in suggestions.SUGGEST_TARGET.items():
            self.assertIn(tool, suggestions.SUGGEST_AFTER, tool)
            self.assertIn(target, registry, (tool, target))


    def test_shown_event_and_web_localization_wired(self):
        # items 3+7: the event exists at the append sites; the web quick path localizes.
        qa = (ROOT_DIR / "apps/api/app/quick_answers.py").read_text(encoding="utf-8")
        tg = (ROOT_DIR / "apps/api/app/telegram_channel.py").read_text(encoding="utf-8")
        conv = (ROOT_DIR / "apps/api/app/conversations_api.py").read_text(encoding="utf-8")
        self.assertIn('"suggestion.shown"', qa)
        self.assertIn('"suggestion.shown"', tg)
        self.assertIn("localize_reply(quick, ar)", conv)


if __name__ == "__main__":
    unittest.main()
