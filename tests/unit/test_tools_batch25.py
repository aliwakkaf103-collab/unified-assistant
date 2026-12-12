"""Batch 25 (TOOLS round 4): 25 pure deterministic tools + slim-catalog prefix compaction.
One answer pin + route pin per tool (EN and AR), ValueError -> None handoff pins.
Names cross-checked against the full registry (201 tools after this batch) - zero collisions.
"""
import re
import sys
import unittest

from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import quick_answers as q  # noqa: E402
from app.answer_tools_b25 import TOOLS as answer_tools_b25_TOOLS  # noqa: E402


class TestBatch25Tools(unittest.TestCase):
    def test_pregnancy_week(self):
        days = (date.today() - date(2026, 8, 1)).days
        if not (0 <= days <= 310):
            self.skipTest("date-dependent pin outside the 44-week window")
        out = q.answer("pregnant since 2026-08-01")
        self.assertTrue(out.startswith(f"week {days // 7} + {days % 7} days, due date about 2027-05-08"))
        self.assertEqual(q.route("حامل من 2026-08-01"), ("pregnancy.week", {"lmp": "2026-08-01"}))

    def test_gold_karat(self):
        self.assertEqual(q.answer("gold 21k"), "21k gold = 87.5% pure\nWant a currency converted too?")
        self.assertEqual(q.answer("دهب عيار 21 بسعر 75"),
                         "21k gold = 87.5% pure; at 75 per 24k gram, one 21k gram ~= 65.62 (before making charges)\nبدك تحول عملة كمان؟")
        self.assertIsNone(q.answer("gold 23k"))

    def test_generator_fuel(self):
        self.assertIn("0.34 L/hour", q.answer("generator 20 liters load 800 w"))
        self.assertIn("58.1 hours", q.answer("مولده 20 ليتر وحمل 800 واط"))

    def test_load_calc(self):
        self.assertEqual(q.answer("load 150,60,800 w capacity 1500 w"),
                         "total load 1010 W (3 items); fits in 1500 W with 490 W to spare (keep ~25% extra for startup surges)\nWant the generator fuel for that load?")
        self.assertEqual(q.route("حمل 150,60,800 واط"), ("load.calc", {"items": "150,60,800"}))
        self.assertIn("over capacity by 10 W", q.answer("load 150,60,800 w capacity 1000 w"))

    def test_heater_watts(self):
        self.assertEqual(q.answer("heater for 12 m2"),
                         "room 12 m2: about 1200 W of heating (100 W per m2, average insulation and ceiling height)\nWant the cost of running it?")
        self.assertEqual(q.route("دفايه لغرفه 12 متر"), ("heater.watts", {"area_m2": "12"}))

    def test_tank_calc(self):
        self.assertEqual(q.answer("tank 100 x 50 x 60 cm"), "tank 100x50x60 cm: 300 L (0.3 m3)\nWant the volume in other units?")
        self.assertEqual(q.answer("fill 1000 l at 20 lpm"), "1000 L at 20 L/min: about 50 minutes to fill\nWant the volume in other units?")
        self.assertEqual(q.route("خزان 100 في 50 في 60 سم"),
                         ("tank.calc", {"length_cm": "100", "width_cm": "50", "height_cm": "60"}))

    def test_concrete_mix(self):
        self.assertIn("14 bags of cement", q.answer("concrete 2 m3"))
        self.assertIn("0.88 m3 sand", q.answer("بيتون 2 متر مكعب"))

    def test_blocks_wall(self):
        self.assertIn("125 blocks 40x20 cm", q.answer("blocks for 10 m2"))
        self.assertEqual(q.route("بلوك لجدار 10 متر"), ("blocks.wall", {"area_m2": "10"}))

    def test_solar_payback(self):
        self.assertIn("pays back in about 5 years", q.answer("solar payback 3000 cost 100 kwh at 0.5"))
        self.assertEqual(q.route("رد راس مال شمسي 3000 توفير 100 كيلواط بـ 0.5"),
                         ("solar.payback", {"cost": "3000", "monthly_kwh": "100", "price_per_kwh": "0.5"}))

    def test_battery_charge(self):
        self.assertEqual(q.answer("charge 100 ah at 10 a"),
                         "battery 100 Ah at 10 A: about 12 hours (includes ~20% charging losses)\nWant backup time for the night too?")
        self.assertEqual(q.route("شحن بطاريه 100 امبير ساعه بـ 10 امبير"), ("battery.charge", {"ah": "100", "amps": "10"}))

    def test_meeting_overlap(self):
        self.assertIn("no overlap", q.answer("meeting overlap utc 3 utc -5"))
        self.assertIn("overlap 12:00-17:00 UTC", q.answer("meeting overlap utc 3 utc 0"))
        self.assertEqual(q.route("اجتماع بين utc 3 و utc -5"), ("meeting.overlap", {"tz1": "3", "tz2": "-5"}))

    def test_date_quarter(self):
        self.assertEqual(q.answer("quarter of 2026-05-11"), "2026-05-11 is in Q2 2026 (ends 2026-06-30, 50 days left)\nWant the weekday of a date too?")
        self.assertEqual(q.route("اي ربع 2026-05-11"), ("date.quarter", {"date": "2026-05-11"}))

    def test_cron_next(self):
        out = q.answer("cron next 0 9 * * 0")
        self.assertTrue(out.startswith("next runs: "))
        # batch 28: a suggestion line may follow the answer - check the times only.
        times = out.split("\n", 1)[0]
        self.assertTrue(all(t.endswith("09:00") for t in times.split(": ", 1)[1].split(", ")))
        self.assertEqual(q.route("مواعيد كرون 0 9 * * 0"), ("cron.next", {"expr": "0 9 * * 0"}))
        self.assertIsNone(q.answer("cron next 99 9 * * 0"))
        self.assertIsNone(q.answer("cron next not a cron"))

    def test_quran_plan(self):
        self.assertIn("pages a day to finish the Quran (604 pages)", q.answer("quran by 2027-02-01"))
        self.assertEqual(q.route("ختم القران قبل 2027-02-01"), ("quran.plan", {"date": "2027-02-01"}))

    def test_pet_food(self):
        self.assertIn("dog 10 kg: about 534 kcal/day", q.answer("dog food 10 kg"))
        self.assertIn("cat 4 kg: about 200 kcal/day", q.answer("اكل قط 4 كيلو"))

    def test_meat_doneness(self):
        self.assertEqual(q.answer("doneness chicken"),
                         "chicken: internal 74 C (always well done, no pink; food-safety guidance, use a thermometer)\nWant the oven temperature converted too?")
        self.assertEqual(q.route("استواء لحم مفروم"), ("meat.doneness", {"kind": "mince"}))
        self.assertIsNone(q.answer("doneness tofu"))

    def test_pan_convert(self):
        self.assertEqual(q.answer("pan 20 cm round"),
                         "round 20 cm = square 17.5 cm (same area 314 cm2); same batter, start checking 5 minutes early\nWant the baking temperature too?")
        # square -> round returns the diameter (first build printed the radius; pinned fixed).
        self.assertEqual(q.answer("pan 20 cm square"),
                         "square 20 cm = round 22.5 cm (same area 400 cm2); same batter, start checking 5 minutes early\nWant the baking temperature too?")
        self.assertEqual(q.route("صينيه 20 سم مربعه"), ("pan.convert", {"size_cm": "20", "shape": "square"}))

    def test_pasta_water(self):
        self.assertEqual(q.answer("pasta 250 g"),
                         "pasta 250 g: 2.5 L water with 17.5 g salt (about 1 L and 7 g salt per 100 g)\nWant the rice water ratio too?")
        self.assertEqual(q.route("معكرونه 250 غرام"), ("pasta.water", {"grams": "250"}))

    def test_sourdough_feed(self):
        self.assertEqual(q.answer("sourdough feed 50 g"),
                         "feed 50 g starter at 1:5:5: 250 g flour + 250 g water (peaks in about 6-12 hours at room temperature)\nWant the dough hydration too?")
        self.assertEqual(q.route("خميره بلديه 50 غرام"), ("sourdough.feed", {"starter_g": "50"}))

    def test_video_size(self):
        self.assertEqual(q.answer("video 10 min at 8 mbps"), "10 min at 8 Mbps: about 600 MB\nWant a print size from a photo too?")
        self.assertEqual(q.route("فيديو 10 دقيقه بـ 8 ميغا"), ("video.size", {"minutes": "10", "mbps": "8"}))

    def test_print_size(self):
        self.assertEqual(q.answer("print 3000 x 2000 px"),
                         "3000x2000 px at 300 dpi: 25.4 x 16.9 cm (10 x 6.7 in)\nWant the pixel density too?")
        self.assertEqual(q.route("طباعه 3000 في 2000 بكسل"), ("print.size", {"width_px": "3000", "height_px": "2000"}))

    def test_bpm_delay(self):
        self.assertEqual(q.answer("delay at 120 bpm"),
                         "at 120 bpm: whole 2000 ms, half 1000 ms, quarter 500 ms, 8th 250 ms, 16th 125 ms\nWant another note value at that tempo?")
        self.assertEqual(q.route("ديلاي 90 bpm"), ("bpm.delay", {"bpm": "90"}))

    def test_probability_dice(self):
        self.assertEqual(q.answer("chance 2d6 at least 8"), "2d6 sum at least 8: 55.56% (20 of 36 outcomes)\nWant different dice too?")
        self.assertEqual(q.route("احتمال 3d6 علي الاقل 10"), ("probability.dice", {"n": "3", "s": "6", "x": "10"}))
        self.assertIn("100%", q.answer("chance 2d6 at least 2"))
        self.assertIn("0%", q.answer("chance 2d6 at least 13"))

    def test_dial_code(self):
        self.assertEqual(q.answer("calling code for germany"), "the calling code for germany is +49\nWant the time there right now?")
        self.assertEqual(q.answer("رمز نداء سوريا"), "the calling code for سوريا is +963\nبدك الوقت هناك هلق؟")
        self.assertIsNone(q.answer("calling code for narnia"))

    def test_quit_savings(self):
        days = (date.today() - date(2026, 1, 1)).days
        self.assertTrue(q.answer("quit savings 5 per day since 2026-01-01").startswith(
            f"{days} days since 2026-01-01: saved {days * 5} so far (5/day)"))
        self.assertEqual(q.route("توفير الاقلاع 50 يوميا من 2026-01-01"),
                         ("quit.savings", {"per_day": "50", "since": "2026-01-01"}))

    def test_valueerror_hands_off_to_brain(self):
        # bad inputs stay a clean None so the brain takes over (never a wrong number).
        self.assertIsNone(q.answer("pregnant since 2027-01-01"))
        self.assertIsNone(q.answer("gold 99k"))
        self.assertIsNone(q.answer("heater for -3 m2"))
        self.assertIsNone(q.answer("charge 0 ah at 10 a"))
        self.assertIsNone(q.answer("quit savings 5 per day since 2027-01-01"))


class TestBatch25Registry(unittest.TestCase):
    def test_new_tools_registered_everywhere(self):
        from app import answer_tools, chat_actions, quick_answers
        new = {name for name in answer_tools_b25_TOOLS}
        for name in new:
            self.assertIn(name, answer_tools.TOOLS, name)
            self.assertIn(name, chat_actions.TOOLS, name)
            self.assertIn(name, quick_answers._TOOLS, name)

    def test_no_name_collisions(self):
        from app import chat_actions
        self.assertEqual(len(chat_actions.TOOLS), 201)

    def test_family_purposes_exist(self):
        from app import brain_catalog, chat_actions
        for name in answer_tools_b25_TOOLS:
            fam = brain_catalog.family_of(name)
            self.assertIn(fam, brain_catalog.FAMILY_PURPOSE, fam)
            self.assertTrue(brain_catalog.FAMILY_PURPOSE[fam].strip())
        live = {brain_catalog.family_of(t) for t in chat_actions.TOOLS if t != "api"}
        live |= {op.split(".")[0] for op in chat_actions.API_OPS}
        live.add("api")
        dead = set(brain_catalog.FAMILY_PURPOSE) - live
        self.assertEqual(dead, set(), f"dead families: {dead}")

    def test_catalog_prefix_compaction(self):
        # the family prefix is printed once per line; full dotted names stay only in core schemas.
        from app import brain_catalog, chat_actions
        slim = chat_actions.TOOLS_PROMPT
        self.assertIn("date: add(", slim)
        self.assertNotIn("date: date.add(", slim)
        for name in chat_actions.TOOLS:
            if name in brain_catalog.CORE_SET:
                continue
            fam, rest = name.split(".", 1)
            self.assertIn(fam + ": ", slim, name)
            self.assertRegex(slim, r"(?s)" + re.escape(fam) + r": [^;]*\b" + re.escape(rest), name)

    def test_prompt_size(self):
        from app import brain, chat_actions, phone_nl
        self.assertLess(len(chat_actions.TOOLS_PROMPT), 11500)
        # 19619 measured on b25 with 201 tools (19872 after b26's sentence extension); the budget is 20000.
        self.assertLess(len(phone_nl._SYSTEM + brain.now_line()), 20000)

    def test_new_aliases(self):
        from app import brain
        for alias, real in (("pregnancy", "pregnancy.week"), ("gold", "gold.karat"),
                            ("generator", "generator.fuel"), ("heater", "heater.watts"),
                            ("concrete", "concrete.mix"), ("quarter", "date.quarter"),
                            ("quran", "quran.plan"), ("khatma", "quran.plan"),
                            ("doneness", "meat.doneness"), ("pasta", "pasta.water"),
                            ("sourdough", "sourdough.feed"), ("bpm", "bpm.delay")):
            self.assertEqual(brain.TOOL_ALIASES[alias], real)


if __name__ == "__main__":
    unittest.main()
