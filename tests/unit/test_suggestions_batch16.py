import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import app.answer_tools  # noqa: E402,F401  (base first: b13 imports helpers from it)
from app import answer_quality, answer_tools_b13, quick_answers as qa, suggestions  # noqa: E402


class Batch16Routes(unittest.TestCase):
    def assertRoutes(self, text, tool):
        r = qa.route(text)
        self.assertIsNotNone(r, text)
        self.assertEqual(r[0], tool, text)

    def test_water_intake(self):
        for p in ("how much water should i drink for 70 kg", "i weigh 70 kg, how much water",
                  "كم لتر مي لازم اشرب وزني 70", "وزني 70 كيلو كم مي اشرب"):
            self.assertRoutes(p, "water.intake")
        self.assertEqual(qa.route("how much water should i drink for 70 kg")[1], {"weight_kg": "70"})

    def test_ideal_weight(self):
        for p in ("ideal weight for 180 cm", "ideal weight for 165 cm female", "شو وزني المثالي طولي 180", "الوزن المثالي لطول 170"):
            self.assertRoutes(p, "ideal.weight")
        self.assertEqual(qa.route("ideal weight for 165 cm female")[1]["sex"], "female")
        self.assertEqual(qa.route("ideal weight for 180 cm")[1]["sex"], "male")

    def test_bp_category(self):
        for p in ("is 120/80 a good blood pressure", "blood pressure 140 90", "ضغطي 120/80", "ضغطي 130 على 85"):
            self.assertRoutes(p, "bp.category")
        self.assertEqual(qa.route("ضغطي 130 على 85")[1], {"systolic": "130", "diastolic": "85"})

    def test_heart_zones(self):
        for p in ("heart rate zones for 22", "نبضي المثالي عمري 22"):
            self.assertRoutes(p, "heart.zones")

    def test_pomodoro(self):
        for p in ("pomodoro for 3 hours", "pomodoro plan for 90 minutes", "بدي أذاكر 3 ساعات بومودورو"):
            self.assertRoutes(p, "pomodoro.plan")
        self.assertEqual(qa.route("pomodoro for 3 hours")[1], {"minutes": "180.0"})
        self.assertEqual(qa.route("pomodoro plan for 90 minutes")[1], {"minutes": "90"})

    def test_word_goal(self):
        for p in ("word goal 50000 words in 30 days", "بدي أكتب 50000 كلمه ب 30 يوم"):
            self.assertRoutes(p, "word.goal")
        self.assertEqual(qa.route("word goal 50000 words in 30 days")[1], {"total_words": "50000", "days": "30"})

    def test_attendance(self):
        for p in ("i attended 30 of 40", "attendance 30 of 40 target 75", "حاضر 30 من 40 محاضره"):
            self.assertRoutes(p, "attendance.calc")
        self.assertEqual(qa.route("attendance 30 of 40 target 75")[1], {"attended": "30", "total": "40", "target_percent": "75"})

    def test_paint(self):
        for p in ("paint for a 4x5 room", "paint for 4x5x3 room", "دهان لغرفة 4 في 5"):
            self.assertRoutes(p, "paint.calc")
        self.assertEqual(qa.route("paint for 4x5x3 room")[1], {"length_m": "4", "width_m": "5", "height_m": "3"})

    def test_phone_info(self):
        for p in ("whose number is 0991234567", "شو شركة الرقم 0991234567"):
            self.assertRoutes(p, "phone.info")
        self.assertIn("Syriatel", qa.answer("whose number is 0991234567"))
        self.assertIn("MTN", qa.answer("whose number is 0941234567"))

    def test_unit_price(self):
        for p in ("cheaper 500 for 3 or 750 for 4", "اي ارخص 500 ب 3 ولا 750 ب 4"):
            self.assertRoutes(p, "unit.price")
        self.assertIn("pack 2 is cheaper", qa.answer("cheaper 500 for 3 or 750 for 4"))

    def test_rule_three(self):
        for p in ("rule of three 5 10 8", "القاعدة الثلاثية 5 10 8"):
            self.assertRoutes(p, "rule.three")

    def test_budget_split(self):
        for p in ("split my salary 3000", "قسم راتبي 3000"):
            self.assertRoutes(p, "budget.split")
        self.assertIn("needs 1500", qa.answer("split my salary 3000"))

    def test_number_words_ar(self):
        for p in ("1500 in arabic words", "اكتب 1500 بالحروف", "تفقيط 250"):
            self.assertRoutes(p, "number.words_ar")
        self.assertIn("ألف وخمسمئة", qa.answer("1500 in arabic words"))

    def test_digit_convert(self):
        for p in ("1234 in arabic digits", "١٢٣٤ in english digits", "حول الأرقام ١٢٣٤ لانجليزي"):
            self.assertRoutes(p, "digit.convert")
        r = qa.route("١٢٣٤ in english digits")
        self.assertEqual(r[1]["to"], "western")
        self.assertIn("١٢٣٤", r[1]["text"])

    def test_tashkeel_and_normalize(self):
        self.assertRoutes("remove tashkeel from: بِسْمِ الله", "arabic.strip_tashkeel")
        self.assertRoutes("شيل التشكيل عن بِسْمِ اللَّهِ", "arabic.strip_tashkeel")
        self.assertRoutes("normalize arabic: إبراهيم", "arabic.normalize")
        self.assertRoutes("وحد حروف إبراهيم", "arabic.normalize")
        self.assertNotIn("ِ", qa.answer("شيل التشكيل عن بِسْمِ اللَّهِ"))

    def test_feels_like(self):
        for p in ("feels like 35 humidity 60", "feels like 5 c wind 20", "شو الحرارة المحسوسة 35"):
            self.assertRoutes(p, "feels.like")
        self.assertEqual(qa.route("feels like 35 humidity 60")[1], {"temp_c": "35", "humidity_percent": "60"})

    def test_period_next(self):
        for p in ("next period last 2026-12-01", "دورتي اخرها 2026-12-01 كل 28 يوم"):
            self.assertRoutes(p, "period.next")
        self.assertEqual(qa.route("دورتي اخرها 2026-12-01 كل 28 يوم")[1], {"last": "2026-12-01", "cycle_days": "28"})

    def test_steps_extra_phrasings(self):
        for p in ("how many steps is 5 km", "5 كيلو كم خطوه"):
            self.assertRoutes(p, "steps.convert")
        self.assertIn("6667 steps", qa.answer("how many steps is 5 km"))

    def test_misroute_regression(self):
        for p in ("how much water is in the sea", "blood money", "ضغطي كتير عليه", "paint the town red",
                  "whose number is it", "rule of three fingers", "split up with my girlfriend",
                  "1500 words essay", "word goal is to finish", "حاضر يا معلم"):
            self.assertIsNone(qa.route(p), p)


class Batch16Suggestions(unittest.TestCase):
    def test_suggestion_appended_on_success(self):
        out = qa.answer("1500 in arabic words")
        self.assertIn("Want the digits in the other shape too?", out)
        out_ar = qa.answer("اكتب 1500 بالحروف")
        self.assertIn("بدك الأرقام بالشكل التاني كمان؟", out_ar)

    def test_no_suggestion_for_unmapped_tool(self):
        # batch 24 mapped steps.convert (it now offers pace.calc); arabic.strip_tashkeel stays unmapped.
        out = qa.answer("strip tashkeel أَهْلًا")
        self.assertNotIn("Want", out)

    def test_no_suggestion_after_failure(self):
        self.assertEqual(suggestions.for_answer("fx.rate", "I have no rate for XXX to YYY", False), "")
        self.assertEqual(suggestions.for_answer("weather.now", "ما قدرت أوصل للمصدر هلق", True), "")
        self.assertEqual(suggestions.for_answer("fx.rate", "", False), "")

    def test_ar_en_parity(self):
        for tool, pair in suggestions.SUGGEST_AFTER.items():
            self.assertEqual(len(pair), 2, tool)
            self.assertTrue(pair[0].strip() and pair[1].strip(), tool)
            self.assertRegex(pair[1], "[\u0600-\u06ff]", tool)
            self.assertNotRegex(pair[0], "[\u0600-\u06ff]", tool)

    def test_suggestions_are_offers_not_action_claims(self):
        for tool, (en, ar) in suggestions.SUGGEST_AFTER.items():
            self.assertEqual(answer_quality.guard_action_claims(en), en, tool)
            self.assertEqual(answer_quality.guard_action_claims(ar), ar, tool)


class Batch16Ledger(unittest.TestCase):
    def test_every_b13_tool_routed_or_listed(self):
        tools = set(answer_tools_b13.TOOLS)
        routed = set(qa.ROUTED_B13)
        model_only = set(qa.MODEL_ONLY_B13)
        self.assertEqual(tools, routed | model_only)
        self.assertFalse(routed & model_only)
        for name, reason in qa.MODEL_ONLY_B13.items():
            self.assertIn(name, tools)
            self.assertTrue(reason.strip())


if __name__ == "__main__":
    unittest.main()
