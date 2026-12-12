import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import quick_answers as qa  # noqa: E402


class Route(unittest.TestCase):
    def test_weather(self):
        self.assertEqual(qa.route("weather in Damascus"), ("weather.now", {"place": "damascus"}))
        self.assertEqual(qa.route("What's the weather like in London today?"), ("weather.now", {"place": "london"}))
        self.assertEqual(qa.route("شو الطقس بدمشق")[0], "weather.now")
        self.assertEqual(qa.route("طقس حلب"), ("weather.now", {"place": "حلب"}))
        self.assertEqual(qa.route("forecast for Homs")[0], "weather.forecast")

    def test_fx(self):
        self.assertEqual(qa.route("100 usd to eur"), ("fx.rate", {"amount": "100", "from": "usd", "to": "eur"}))
        self.assertEqual(qa.route("١٠٠ دولار بالليرة")[0], "fx.rate")
        self.assertEqual(qa.route("convert 5 euros in dollars")[0], "fx.rate")

    def test_crypto_prayer_holiday(self):
        self.assertEqual(qa.route("bitcoin price"), ("crypto.price", {"coin": "bitcoin"}))
        self.assertEqual(qa.route("سعر البيتكوين")[0], "crypto.price")
        self.assertEqual(qa.route("prayer times in Damascus, Syria"), ("prayer.times", {"city": "damascus", "country": "syria"}))
        self.assertEqual(qa.route("مواقيت الصلاة بدمشق، سوريا")[0], "prayer.times")
        self.assertEqual(qa.route("next holidays in Germany"), ("holiday.next", {"country": "germany"}))
        self.assertEqual(qa.route("العطل في سوريا")[0], "holiday.next")

    def test_who_what(self):
        self.assertEqual(qa.route("who is Albert Einstein"), ("wiki.summary", {"title": "Albert Einstein"}))
        self.assertEqual(qa.route("من هو نزار قباني"), ("wiki.summary", {"title": "نزار قباني"}))
        self.assertEqual(qa.route("what is photosynthesis")[0], "wiki.summary")

    def test_never_hijacks_other_requests(self):
        for t in ["what is the weather", "who is the tallest man", "what is my balance", "remind me to check the weather in Homs",
                  "ذكرني اتصل بأمي", "افتح الواتساب", "ما هو الوقت", "من هو افضل لاعب", "", "x" * 200, "what is it"]:
            self.assertIsNone(qa.route(t), t)

    def test_answer_runs_tool_and_falls_through(self):
        with mock.patch.dict(qa._TOOLS, {"weather.now": lambda a: "ok " + a["place"]}):
            self.assertEqual(qa.answer("weather in Homs"), "ok homs\nWant tomorrow's forecast too?")  # b16: suggestion line appended
        def boom(a): raise ValueError("nope")
        with mock.patch.dict(qa._TOOLS, {"wiki.summary": boom}):
            self.assertIsNone(qa.answer("who is Nobody Here"))
        self.assertIsNone(qa.answer("hello there friend"))


class Wired(unittest.TestCase):
    def test_telegram_answers_without_the_model(self):
        from app import telegram_channel as tg
        src = Path(tg.__file__).read_text()
        # batch 24 item 22: the call now threads last_offer; the pin follows the call shape.
        self.assertIn("quick_answers.answer(text,", src)
        self.assertLess(src.index("quick_answers.answer(text,"), src.index("phone_nl.run_plan("))


class Arabic(unittest.TestCase):
    def test_arabic_currency_with_article_and_taa_marbuta(self):
        from app import live_tools as lt
        self.assertEqual(lt.cur_code("الليرة"), "SYP"); self.assertEqual(lt.cur_code("ليرة"), "SYP"); self.assertEqual(lt.cur_code("الدولار"), "USD")
        self.assertEqual(lt.cur_code("اليورو"), "EUR")

    def test_prayer_city_has_no_trailing_comma(self):
        self.assertEqual(qa.route("مواقيت الصلاة بدمشق، سوريا")[1]["city"], "دمشق")

    def test_money_format(self):
        from app import live_tools as lt
        self.assertEqual(lt._money(12173.3), "12,173.30"); self.assertEqual(lt._money(0.000123456789), "0.000123457")


class Localize(unittest.TestCase):
    def test_arabic_in_arabic_out(self):
        from app import telegram_channel as tg
        r = tg.localize_reply("I searched but found no reliable results for 'مين الاجلح'. Try different key words. (checked 2026-12-07 10:28 UTC)", True)
        self.assertIn("بحثت وما لقيت نتائج موثوقة عن 'مين الاجلح'", r); self.assertNotIn("checked", r); self.assertNotIn("Try different", r)
        self.assertIn("للمصدر", tg.localize_reply("I couldn't reach the live source right now, try again in a minute.", True))
        self.assertIn("ما لقيت مكان اسمه 'xx'", tg.localize_reply("I couldn't find a place called 'xx'", True))
        self.assertIn("من USD إلى SYP", tg.localize_reply("I have no rate for USD to SYP", True))

    def test_english_untouched_and_errors_path_localizes(self):
        from app import telegram_channel as tg
        e = "I couldn't reach the live source right now, try again in a minute."
        self.assertEqual(tg.localize_reply(e, False), e)
        self.assertIn("للمصدر", tg.humanize_tool_errors("web.search: " + e, True))
        self.assertEqual(tg.localize_reply("Paris is nice", True), "Paris is nice")
