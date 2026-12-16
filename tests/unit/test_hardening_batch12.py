"""Program batch 12: my own suggestions applied (items 264-288).
Every fix here came from a behavioral probe of origin/main; each is pinned, and the
drift tests recompute consistency claims from the real registries so a future change
that breaks them fails here. No model calls."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import answer_tools, live_tools  # noqa: E402
from app import quick_answers as qa  # noqa: E402


class TestFxValidation(unittest.TestCase):
    def test_garbage_no_longer_misroutes(self):
        self.assertIsNone(qa.route("علي كم الساعة"))
        # batch 13 routes steps/km phrasings to steps.convert on purpose; the guard here is that they never reach fx.rate.
        self.assertEqual(qa.route("10000 steps in km"), ("steps.convert", {"steps": "10000"}))
        self.assertEqual(qa.route("5 كيلو كم خطوه"), ("steps.convert", {"km": "5"}))  # b16: AR steps phrasing routed like the EN one above

    def test_real_pairs_still_route(self):
        self.assertEqual(qa.route("usd to syp"), ("fx.rate", {"amount": "1", "from": "usd", "to": "syp"}))
        self.assertEqual(qa.route("دولار الى ليرة"), ("fx.rate", {"amount": "1", "from": "دولار", "to": "ليره"}))
        self.assertEqual(qa.route("100 دولار بكم ليره"), ("fx.rate", {"amount": "100", "from": "دولار", "to": "ليره"}))
        self.assertEqual(qa.route("price of eur to usd"), ("fx.rate", {"amount": "1", "from": "eur", "to": "usd"}))

    def test_bare_dollar_rate_defaults_to_lira(self):
        self.assertEqual(qa.route("سعر الدولار"), ("fx.rate", {"amount": "1", "from": "USD", "to": "SYP"}))
        self.assertEqual(qa.route("كم سعر الدولار"), ("fx.rate", {"amount": "1", "from": "USD", "to": "SYP"}))
        self.assertEqual(qa.route("سعر اليورو"), ("fx.rate", {"amount": "1", "from": "EUR", "to": "SYP"}))


class TestUnitRouting(unittest.TestCase):
    def test_bkam_unit_questions(self):
        self.assertEqual(qa.route("5 كيلو كم متر"), ("unit.convert", {"value": "5", "from": "km", "to": "m"}))
        self.assertEqual(qa.route("10 انش كم سم"), ("unit.convert", {"value": "10", "from": "in", "to": "cm"}))
        self.assertEqual(qa.route("72 فهرنهايت كم مئوية"), ("unit.convert", {"value": "72", "from": "f", "to": "c"}))
        self.assertEqual(qa.route("100 باوند كم كيلو"), ("unit.convert", {"value": "100", "from": "lb", "to": "kg"}))
        self.assertEqual(qa.route("5 كم كم متر"), ("unit.convert", {"value": "5", "from": "km", "to": "m"}))

    def test_kilo_distance_disambiguation(self):
        self.assertEqual(qa.route("كم متر ب 5 كيلو"), ("unit.convert", {"value": "5", "from": "km", "to": "m"}))
        # كيلو against a weight unit stays kilograms
        self.assertEqual(qa.route("كم غرام ب 2 كيلو"), ("unit.convert", {"value": "2", "from": "kg", "to": "g"}))

    def test_answers_are_real(self):
        # batch 20: unit.convert answers now carry the approved follow-up offer.
        self.assertEqual(qa.answer("5 كيلو كم متر"), "5 km = 5000 m\nبدك تحول وحدة أو قيمة تانية؟")
        self.assertIn("22.2222 C", qa.answer("72 فهرنهايت كم مئوية"))
        self.assertIn("45.3592", qa.answer("100 باوند كم كيلو"))

    def test_unit_words_resolve(self):
        valid = set(answer_tools._UNITS) | {"c", "f", "k"}
        for word, unit in qa._UNIT_WORDS.items():
            self.assertIn(unit, valid, word)


class TestDefaults(unittest.TestCase):
    def test_qibla_defaults_and_no_direction_city(self):
        for t in ("qibla", "qibla direction", "اتجاه القبله", "القبله"):
            self.assertEqual(qa.route(t), ("qibla.direction", {"city": "damascus"}), t)
        self.assertEqual(qa.route("qibla from beirut"), ("qibla.direction", {"city": "beirut"}))
        self.assertEqual(qa.route("اتجاه القبله من حلب"), ("qibla.direction", {"city": "aleppo"}))

    def test_weather_and_prayer_defaults(self):
        self.assertEqual(qa.route("weather"), ("weather.now", {"place": "damascus"}))
        self.assertEqual(qa.route("شو الطقس"), ("weather.now", {"place": "damascus"}))
        self.assertEqual(qa.route("prayer times"), ("prayer.times", {"city": "damascus", "country": "Syria"}))
        self.assertEqual(qa.route("مواقيت الصلاة"), ("prayer.times", {"city": "damascus", "country": "Syria"}))
        # explicit cities unchanged
        self.assertEqual(qa.route("weather in london"), ("weather.now", {"place": "london"}))
        r = qa.route("مواقيت الصلاة بحلب")
        self.assertEqual(r[0], "prayer.times")
        self.assertEqual(r[1]["country"], "Syria")

    def test_default_constant_consistency(self):
        self.assertEqual(qa.DEFAULT_COUNTRY, qa._CITY_COUNTRY[qa.DEFAULT_CITY])
        self.assertEqual(qa._QIBLA_CITY["دمشق"], qa.DEFAULT_CITY)

    def test_moon_ar_coverage(self):
        for t in ("طور القمر", "طور قمر الليله", "حالة القمر", "moon phase"):
            self.assertEqual(qa.route(t), ("moon.phase", {}), t)

    def test_qibla_cities_in_prayer_table(self):
        missing = set(qa._QIBLA_CITY.values()) - set(qa._CITY_COUNTRY)
        self.assertEqual(missing, set(), f"qibla cities missing prayer coverage: {missing}")


class TestPercentAndMath(unittest.TestCase):
    def test_percent_is(self):
        self.assertEqual(qa.route("15 is what percent of 200"), ("percent.calc", {"kind": "is", "x": "15", "y": "200"}))
        self.assertEqual(qa.route("what percent of 200 is 15"), ("percent.calc", {"kind": "is", "x": "15", "y": "200"}))
        self.assertEqual(qa.route("كم نسبه 15 من 200"), ("percent.calc", {"kind": "is", "x": "15", "y": "200"}))
        self.assertEqual(qa.route("نسبه 15 من 200"), ("percent.calc", {"kind": "is", "x": "15", "y": "200"}))
        self.assertIn("7.5%", qa.answer("كم نسبه 15 من 200"))

    def test_existing_percent_untouched(self):
        self.assertEqual(qa.route("15% of 200"), ("percent.calc", {"kind": "of", "x": "15", "y": "200"}))
        self.assertEqual(qa.route("15% من 200"), ("percent.calc", {"kind": "of", "x": "15", "y": "200"}))

    def test_whats_prefix(self):
        self.assertEqual(qa.route("whats 5*5"), ("calc", {"expr": "5*5"}))
        self.assertEqual(qa.answer("whats 5*5"), "5*5 = 25")


class TestSmalltalk(unittest.TestCase):
    def test_new_phrases(self):
        for t in ("ممنونك", "تمام", "اوكي", "see you", "goodnight", "good night"):
            r = qa.route(t)
            self.assertIsNotNone(r, t)
            self.assertEqual(r[0], "smalltalk", t)
            self.assertTrue(qa.answer(t), t)


class TestLocalizationCoverage(unittest.TestCase):
    def _user_facing_strings(self):
        src = (ROOT_DIR / "apps/api/app/live_tools.py").read_text(encoding="utf-8")
        out = []
        for m in re.finditer(r'raise ValueError\(\s*(f?"([^"\n]*)"|_UNAVAILABLE)', src):
            out.append(m.group(2) if m.group(2) is not None else "I couldn't reach the live source right now, try again in a minute.")
        for m in re.finditer(r'return f"(I [^"\n]*|No [^"\n]*)"', src):
            out.append(m.group(1))
        return out

    def test_every_live_tools_message_has_arabic(self):
        from app import telegram_channel as tc

        missing = []
        for tmpl in self._user_facing_strings():
            rendered = re.sub(r"\{[^}]*\}", "ZZ", tmpl)
            if tc.humanize_tool_errors(rendered, True) == rendered:
                missing.append(tmpl)
        self.assertEqual(missing, [])

    def test_new_translations(self):
        from app import telegram_channel as tc

        self.assertIn("بين 1 و 7", tc.localize_reply("days must be 1 to 7", True))
        self.assertIn("1975", tc.localize_reply("year must be between 1975 and 2075", True))
        self.assertIn("ما في عطل", tc.localize_reply("No more public holidays listed for SY this year (Nager.Date, fetched x).", True))
        self.assertIn("عملة رقمية", tc.localize_reply("use a coin id like bitcoin and a currency like usd", True))
        self.assertIn("رمز دولة", tc.localize_reply("use a 2-letter country code like US or DE", True))
        self.assertIn("غير صالح", tc.localize_reply("that number is not valid", True))

    def test_unit_convert_errors_translated(self):
        from app import telegram_channel as tc

        self.assertIn("وحدة غير معروفة", tc.humanize_tool_errors("unknown unit; known: cm, m", True))
        self.assertIn("ما بقدر حوّل", tc.humanize_tool_errors("cannot convert kg to m", True))


class TestRegistryConsistency(unittest.TestCase):
    def test_no_dangling_routes(self):
        src = (ROOT_DIR / "apps/api/app/quick_answers.py").read_text(encoding="utf-8")
        routed = set(re.findall(r'return "([a-z]+\.[a-z_]+)"', src))
        self.assertEqual(routed - set(qa._TOOLS), set())

    def test_every_tool_callable(self):
        for name, fn in qa._TOOLS.items():
            self.assertTrue(callable(fn), name)

    def test_cur_codes_valid(self):
        for name, code in live_tools._CUR.items():
            self.assertRegex(code, r"^[A-Z]{3}$", name)


if __name__ == "__main__":
    unittest.main()
