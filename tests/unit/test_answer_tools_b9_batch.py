"""Program batch 9: the 25 new exact local answer tools (money, health, school, converters)
plus the three conservative quick_answers routes (zakat, qibla, moon phase)."""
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

from app import answer_tools as at  # noqa: E402
from app import answer_quality, chat_actions, phone_nl  # noqa: E402
from app import quick_answers as qa  # noqa: E402


def r(tool, **a):
    return at.run(tool, a)


NAMES = ["zakat.calc", "vat.calc", "fuel.trip_cost", "fuel.economy", "electricity.cost", "inflation.calc", "savings.goal",
         "salary.convert", "rent.rule", "bmr.calc", "macros.calc", "pace.calc", "sleep.cycles", "due_date.calc",
         "grade.needed", "gpa.calc", "reading.time", "qibla.direction", "moon.phase", "iban.validate",
         "password.strength", "morse.codec", "url.codec", "cooking.convert", "data.download_time"]



def _assert_discoverable(case, name):
    # batch 25: slim family lines print the prefix once ("date: add(...)" instead of
    # "date: date.add(...)"), so a non-core tool shows as its family line plus bare name.
    from app import brain_catalog, phone_nl
    if name in brain_catalog.CORE_SET:
        case.assertIn(name, phone_nl._SYSTEM, name)
    else:
        fam, rest = name.split(".", 1)
        case.assertIn(fam + ": ", phone_nl._SYSTEM, name)
        case.assertRegex(phone_nl._SYSTEM, re.escape(fam) + r": [^;]*\b" + re.escape(rest), name)

class TestRegistered(unittest.TestCase):
    def test_registered_and_in_prompt(self):
        self.assertEqual(len(NAMES), 25)
        for n in NAMES:
            self.assertIn(n, at.TOOLS)
            self.assertIn(n, chat_actions.TOOLS)
            _assert_discoverable(self, n)
        self.assertLess(len(phone_nl._SYSTEM), answer_quality.PROMPT_BUDGET)


class TestMoney(unittest.TestCase):
    def test_zakat(self):
        self.assertIn("250", r("zakat.calc", wealth=10000))
        self.assertIn("below nisab", r("zakat.calc", wealth=500, nisab=1000))
        self.assertIn("must be", r("zakat.calc", wealth="x"))

    def test_vat(self):
        self.assertIn("116", r("vat.calc", amount=100, rate_percent=16, mode="add"))
        self.assertIn("net 100", r("vat.calc", amount=116, rate_percent=16, mode="remove"))
        self.assertIn("mode", r("vat.calc", amount=1, rate_percent=1, mode="x"))

    def test_fuel(self):
        self.assertIn("cost 42", r("fuel.trip_cost", distance_km=300, liters_per_100km=7, price_per_liter=2))
        self.assertIn("8 L/100km", r("fuel.economy", km=450, liters=36))
        self.assertIn("cost 84", r("fuel.trip_cost", distance_km=300, liters_per_100km=7, price_per_liter=2, round_trip=True))

    def test_electricity(self):
        self.assertIn("15 kWh", r("electricity.cost", watts=100, hours_per_day=5, days=30, price_per_kwh=0.1))
        self.assertIn("cost 1.5", r("electricity.cost", watts=100, hours_per_day=5, days=30, price_per_kwh=0.1))

    def test_inflation(self):
        self.assertIn("121", r("inflation.calc", amount=100, annual_rate_percent=10, years=2))
        self.assertIn("100 today", r("inflation.calc", amount=121, annual_rate_percent=10, years=2, mode="backward"))

    def test_savings_goal(self):
        self.assertIn("1000", r("savings.goal", target=12000, months=12))
        self.assertIn("946", r("savings.goal", target=12000, months=12, annual_return_percent=12))
        self.assertIn("per month", r("savings.goal", target=5000, by="2027-12-01"))

    def test_salary(self):
        out = r("salary.convert", amount=3000, period="month")
        self.assertIn("36000", out)
        self.assertIn("17.31", out)

    def test_rent(self):
        out = r("rent.rule", monthly_income=2000, rent=700)
        self.assertIn("600", out)
        self.assertIn("35%", out)


class TestHealth(unittest.TestCase):
    def test_bmr(self):
        out = r("bmr.calc", kg=70, cm=175, age=25, sex="male", activity="moderate")
        self.assertIn("BMR 1674", out)
        self.assertIn("TDEE 2594", out)
        self.assertIn("sex", r("bmr.calc", kg=70, cm=175, age=25, sex="x"))

    def test_macros(self):
        self.assertIn("protein 200", r("macros.calc", calories=2000, goal="loss"))

    def test_pace(self):
        out = r("pace.calc", distance_km=10, time="50:00", target_km=21.1)
        self.assertIn("5:00 per km", out)
        self.assertIn("1:45:30", out)
        self.assertIn("must be", r("pace.calc", distance_km=10, time="abc"))

    def test_sleep(self):
        self.assertIn("06:45", r("sleep.cycles", bedtime="23:00"))
        self.assertIn("23:15", r("sleep.cycles", wake="07:00"))
        self.assertIn("bedtime or wake", r("sleep.cycles"))

    def test_due_date(self):
        self.assertIn("2027-08-08", r("due_date.calc", last_period="2026-11-01"))


class TestSchool(unittest.TestCase):
    def test_grade_needed(self):
        self.assertIn("not reachable", r("grade.needed", current_percent=80, final_weight_percent=40, target_percent=90))
        self.assertIn("57.5", r("grade.needed", current_percent=95, final_weight_percent=40, target_percent=80))
        self.assertIn("already secured", r("grade.needed", current_percent=100, final_weight_percent=40, target_percent=50))

    def test_gpa(self):
        self.assertIn("3.6", r("gpa.calc", courses=[{"credits": 3, "grade": "A"}, {"credits": 4, "grade": "B+"}]))
        self.assertIn("unknown grade", r("gpa.calc", courses=[{"credits": 3, "grade": "Z"}]))

    def test_reading_time(self):
        self.assertIn("2:00", r("reading.time", text=" ".join(["word"] * 400)))


class TestConverters(unittest.TestCase):
    def test_qibla(self):
        self.assertIn("164.5", r("qibla.direction", city="damascus"))
        self.assertIn("164.6", r("qibla.direction", lat=33.5, lon=36.3))
        self.assertIn("unknown city", r("qibla.direction", city="atlantis"))

    def test_moon(self):
        out = r("moon.phase", date="2026-12-09")
        self.assertIn("illuminated", out)
        self.assertTrue(any(p in out for p in ("new moon", "crescent", "quarter", "gibbous", "full moon")))

    def test_iban(self):
        self.assertIn("valid checksum", r("iban.validate", iban="GB29 NWBK 6016 1331 9268 19"))
        self.assertIn("INVALID", r("iban.validate", iban="GB29 NWBK 6016 1331 9268 20"))
        self.assertIn("not an IBAN", r("iban.validate", iban="12"))

    def test_password(self):
        out = r("password.strength", password="Tr0ub4dor&3")
        self.assertIn("72 bits", out)
        self.assertNotIn("Tr0ub4dor&3", out)
        self.assertIn("48 bits", r("password.strength", length=8))

    def test_morse(self):
        self.assertEqual(r("morse.codec", text="SOS"), "... --- ...")
        self.assertEqual(r("morse.codec", text="... --- ..."), "SOS")

    def test_url(self):
        self.assertEqual(r("url.codec", text="a b&c", mode="encode"), "a%20b%26c")
        self.assertEqual(r("url.codec", text="a%20b%26c", mode="decode"), "a b&c")

    def test_cooking(self):
        self.assertIn("240 g", r("cooking.convert", amount=2, **{"from": "cup", "to": "g", "ingredient": "flour"}))
        self.assertIn("2 cup", r("cooking.convert", amount=240, **{"from": "g", "to": "cup", "ingredient": "flour"}))
        self.assertIn("16 tbsp", r("cooking.convert", amount=1, **{"from": "cup", "to": "tbsp"}))
        self.assertIn("ingredient", r("cooking.convert", amount=1, **{"from": "cup", "to": "g"}))

    def test_download_time(self):
        self.assertIn("9:20", r("data.download_time", size=700, unit="mb", mbps=10))


class TestRoutes(unittest.TestCase):
    def test_zakat_routes(self):
        self.assertEqual(qa.route("zakat on 10000"), ("zakat.calc", {"wealth": "10000"}))
        self.assertEqual(qa.route("زكاة 10000")[0], "zakat.calc")
        self.assertEqual(qa.route("كم الزكاه على 5000"), ("zakat.calc", {"wealth": "5000"}))

    def test_qibla_routes(self):
        self.assertEqual(qa.route("qibla direction from damascus"), ("qibla.direction", {"city": "damascus"}))
        self.assertEqual(qa.route("اتجاه القبله من حلب"), ("qibla.direction", {"city": "aleppo"}))

    def test_moon_routes(self):
        self.assertEqual(qa.route("moon phase"), ("moon.phase", {}))
        self.assertEqual(qa.route("قمر اليوم"), ("moon.phase", {}))

    def test_neighbors_untouched(self):
        self.assertEqual(qa.route("15% of 200")[0], "percent.calc")
        self.assertEqual(qa.route("كم معدل 10 و 20")[0], "misc.quick")
        self.assertIsNone(qa.route("zakat on words"))


if __name__ == "__main__":
    unittest.main()
