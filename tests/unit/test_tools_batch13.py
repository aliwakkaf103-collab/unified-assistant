"""Program batch 13: 25 new exact local tools (items 289-313).
Every tool pinned on known values; routes pinned EN+AR; registry consistency
recomputed from the real registries. No model calls, no network."""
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

from app import answer_tools  # noqa: E402
from app import answer_tools_b13 as b13  # noqa: E402
from app import quick_answers as qa  # noqa: E402


class TestMoneyEveryday(unittest.TestCase):
    def test_unit_price(self):
        out = b13.unit_price({"price1": 10, "qty1": 2, "price2": 18, "qty2": 4})
        self.assertIn("pack 2 is cheaper by 10%", out)
        self.assertRaises(ValueError, b13.unit_price, {"price1": 0, "qty1": 1, "price2": 1, "qty2": 1})

    def test_rule_three(self):
        self.assertIn("2 : 6 = 5 : 15", b13.rule_three({"a": 2, "b": 6, "c": 5}))
        self.assertRaises(ValueError, b13.rule_three, {"a": 0, "b": 1, "c": 1})

    def test_budget_split(self):
        out = b13.budget_split({"income": 3000})
        self.assertIn("needs 1500", out)
        self.assertIn("savings 600", out)

    def test_arabic_number_words(self):
        self.assertEqual(b13.arabic_number_words({"n": 0}), "0 = صفر")
        self.assertEqual(b13.arabic_number_words({"n": 1}), "1 = واحد")
        self.assertIn("ألف", b13.arabic_number_words({"n": 1247}))
        self.assertIn("سبعة وأربعون", b13.arabic_number_words({"n": 1247}))
        self.assertIn("مئتان", b13.arabic_number_words({"n": 200}))
        self.assertIn("مليون", b13.arabic_number_words({"n": 1_000_000}))
        self.assertRaises(ValueError, b13.arabic_number_words, {"n": 10**10})

    def test_digit_convert(self):
        self.assertEqual(b13.digit_convert({"text": "عمره 25", "to": "arabic"}), "عمره ٢٥")
        self.assertEqual(b13.digit_convert({"text": "١٢٣", "to": "western"}), "123")
        self.assertRaises(ValueError, b13.digit_convert, {"text": "1", "to": "klingon"})


class TestHealth(unittest.TestCase):
    def test_steps_convert(self):
        self.assertIn("7.5 km", b13.steps_convert({"steps": 10000}))
        self.assertIn("10000", b13.steps_convert({"km": 7.5}))
        self.assertRaises(ValueError, b13.steps_convert, {})

    def test_water_intake(self):
        self.assertIn("2.5 L", b13.water_intake({"weight_kg": 70}))

    def test_ideal_weight(self):
        out = b13.ideal_weight({"height_cm": 175, "sex": "male"})
        self.assertIn("56.7", out)
        self.assertIn("Devine", out)

    def test_body_fat_navy(self):
        out = b13.body_fat_navy({"sex": "male", "waist_cm": 90, "neck_cm": 40, "height_cm": 175})
        self.assertIn("19.2%", out)
        self.assertRaises(ValueError, b13.body_fat_navy, {"sex": "male", "waist_cm": 30, "neck_cm": 40, "height_cm": 175})

    def test_bp_category(self):
        self.assertIn("normal", b13.bp_category({"systolic": 115, "diastolic": 75}))
        self.assertIn("elevated", b13.bp_category({"systolic": 125, "diastolic": 75}))
        self.assertIn("stage 1", b13.bp_category({"systolic": 128, "diastolic": 82}))
        self.assertIn("stage 2", b13.bp_category({"systolic": 145, "diastolic": 75}))
        self.assertIn("crisis", b13.bp_category({"systolic": 185, "diastolic": 75}))
        # plain-language framing, not medical advice
        self.assertIn("doctor", b13.bp_category({"systolic": 145, "diastolic": 75}))

    def test_heart_zones(self):
        out = b13.heart_zones({"age": 22})
        self.assertIn("max 198 bpm", out)
        self.assertRaises(ValueError, b13.heart_zones, {"age": 200})


class TestCalendar(unittest.TestCase):
    def test_day_of_year(self):
        self.assertIn("day 343 of 2026", b13.day_of_year({"date": "2026-12-09"}))
        self.assertIn("22 day(s) left", b13.day_of_year({"date": "2026-12-09"}))

    def test_easter_known_years(self):
        out = b13.easter_date({"year": 2026})
        self.assertIn("Western Easter 2026-04-05", out)
        self.assertIn("Orthodox Easter 2026-04-12", out)
        out = b13.easter_date({"year": 2024})
        self.assertIn("Western Easter 2024-03-31", out)
        self.assertIn("Orthodox Easter 2024-05-05", out)

    def test_eid_countdown(self):
        out = b13.eid_countdown({"event": "ramadan", "on": "2026-12-09"})
        self.assertIn("Ramadan", out)
        self.assertIn("in 61 day(s)", out)
        self.assertIn("estimate", out)  # honesty label is mandatory
        self.assertRaises(ValueError, b13.eid_countdown, {"event": "christmas", "on": "2026-12-09"})

    def test_hijri_today(self):
        out = b13.hijri_today({"date": "2026-12-09"})
        self.assertIn("1448", out)
        self.assertIn("جمادى الثانية", out)
        self.assertIn("estimate", out)

    def test_period_next(self):
        out = b13.period_next({"last": "2026-12-01", "cycle_days": 28})
        self.assertIn("estimate", out)
        self.assertRaises(ValueError, b13.period_next, {"last": "2026-12-01", "cycle_days": 5})


class TestSchoolFocus(unittest.TestCase):
    def test_attendance_calc(self):
        self.assertIn("75.0%", b13.attendance_calc({"attended": 18, "total": 24, "target_percent": 75}))
        out = b13.attendance_calc({"attended": 10, "total": 24, "target_percent": 75})
        self.assertIn("below", out)
        self.assertRaises(ValueError, b13.attendance_calc, {"attended": 25, "total": 24})

    def test_pomodoro_plan(self):
        out = b13.pomodoro_plan({"minutes": 90})
        self.assertIn("4 pomodoro(s)", out)
        self.assertRaises(ValueError, b13.pomodoro_plan, {"minutes": 99999})

    def test_word_goal(self):
        self.assertIn("1667 words/day", b13.word_goal({"total_words": 50000, "days": 30}))
        self.assertRaises(ValueError, b13.word_goal, {"total_words": 100, "deadline": "2020-01-01"})


class TestTextUtils(unittest.TestCase):
    def test_strip_tashkeel(self):
        self.assertEqual(b13.arabic_strip_tashkeel({"text": "بِسْمِ الله"}), "بسم الله")

    def test_arabic_normalize(self):
        self.assertEqual(b13.arabic_normalize({"text": "إبراهيم على موسى"}), "ابراهيم علي موسي")

    def test_password_gen(self):
        pw = b13.password_gen({"length": 20})
        self.assertEqual(len(pw), 20)
        self.assertRegex(pw, r"[a-z]")
        self.assertRegex(pw, r"[A-Z]")
        self.assertRegex(pw, r"\d")
        self.assertNotEqual(pw, b13.password_gen({"length": 20}))  # secrets-random
        self.assertRaises(ValueError, b13.password_gen, {"length": 3})

    def test_phone_info(self):
        self.assertIn("MTN", b13.phone_info({"number": "+963944123456"}))
        self.assertIn("Syriatel", b13.phone_info({"number": "0993123456"}))
        self.assertIn("Lebanon", b13.phone_info({"number": "+9613123456"}))
        self.assertRaises(ValueError, b13.phone_info, {"number": "abc"})

    def test_feels_like(self):
        self.assertIn("-3.9", b13.feels_like({"temp_c": 2, "wind_kmh": 30}))
        self.assertIn("heat index", b13.feels_like({"temp_c": 35, "humidity_percent": 70}))
        self.assertIn("about the same", b13.feels_like({"temp_c": 20}))

    def test_paint_calc(self):
        self.assertIn("7.3 L", b13.paint_calc({"length_m": 4, "width_m": 3, "height_m": 2.6}))
        self.assertIn("4 L", b13.paint_calc({"area_m2": 20, "coats": 2}))


class TestRoutes(unittest.TestCase):
    def test_steps_routes(self):
        self.assertEqual(qa.route("10000 steps in km"), ("steps.convert", {"steps": "10000"}))
        self.assertEqual(qa.route("5 km in steps"), ("steps.convert", {"km": "5"}))
        self.assertEqual(qa.route("10000 خطوه كم كيلو"), ("steps.convert", {"steps": "10000"}))
        self.assertEqual(qa.route("كم خطوه ب 5 كيلو"), ("steps.convert", {"km": "5"}))
        self.assertIn("7.5 km", qa.answer("10000 steps in km"))

    def test_eid_routes(self):
        self.assertEqual(qa.route("متى رمضان")[0], "eid.countdown")
        self.assertEqual(qa.route("when is ramadan")[1]["event"], "ramadan")
        self.assertEqual(qa.route("when is eid al-adha")[1]["event"], "eid al-adha")
        self.assertEqual(qa.route("كم باقي على العيد")[1]["event"], "")
        self.assertIn("estimate", qa.answer("متى رمضان"))

    def test_hijri_easter_password_dayofyear_routes(self):
        self.assertEqual(qa.route("التاريخ الهجري"), ("hijri.today", {}))
        self.assertEqual(qa.route("hijri date today"), ("hijri.today", {}))
        self.assertEqual(qa.route("easter 2026"), ("easter.date", {"year": "2026"}))
        self.assertEqual(qa.route("متى عيد الفصح 2026"), ("easter.date", {"year": "2026"}))
        self.assertEqual(qa.route("generate a password"), ("password.gen", {}))
        self.assertEqual(qa.route("اعطني كلمة سر"), ("password.gen", {}))
        self.assertEqual(qa.route("day of year"), ("date.dayofyear", {}))
        self.assertEqual(qa.route("كم يوم بالسنه"), ("date.dayofyear", {}))

    def test_neighbors_untouched(self):
        self.assertEqual(qa.route("15% of 200")[0], "percent.calc")
        self.assertEqual(qa.route("usd to syp")[0], "fx.rate")
        self.assertEqual(qa.route("who is messi")[0], "wiki.summary")
        self.assertEqual(qa.route("moon phase"), ("moon.phase", {}))
        self.assertIsNone(qa.route("can you send me the weather"))


class TestRegistryConsistency(unittest.TestCase):
    def test_all_25_registered(self):
        self.assertEqual(len(b13.TOOLS), 25)
        for name in b13.TOOLS:
            self.assertIn(name, answer_tools.TOOLS, name)

    def test_every_tool_callable_with_schema(self):
        for name, (schema, fn) in b13.TOOLS.items():
            self.assertTrue(callable(fn), name)
            self.assertTrue(schema.strip().startswith("{"), name)

    def test_routed_tools_resolve(self):
        src = (ROOT_DIR / "apps/api/app/quick_answers.py").read_text(encoding="utf-8")
        routed = set(re.findall(r'return "([a-z]+\.[a-z_]+)"', src))
        self.assertEqual(routed - set(qa._TOOLS), set())

    def test_no_duplicate_tool_names_across_batches(self):
        self.assertEqual(set(b13.TOOLS) & set(__import__("app.answer_tools_b9", fromlist=["TOOLS"]).TOOLS), set())


if __name__ == "__main__":
    unittest.main()
