import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import app.answer_tools  # noqa: E402,F401  (base first: b17 imports helpers from it)
from app import answer_tools_b17 as b17, quick_answers as qa  # noqa: E402


class Batch17Tools(unittest.TestCase):
    def test_module_contract(self):
        self.assertEqual(len(b17.TOOLS), 25)
        for name, (schema, fn) in b17.TOOLS.items():
            self.assertIn("{", schema, name)
            self.assertTrue(callable(fn), name)

    def test_protein(self):
        self.assertIn("84-112 g/day", b17.protein_goal({"weight_kg": 70}))
        self.assertIn("112-154 g/day", b17.protein_goal({"weight_kg": 70, "activity": "athlete"}))
        with self.assertRaises(ValueError):
            b17.protein_goal({"weight_kg": 70, "activity": "extreme"})

    def test_caffeine(self):
        self.assertIn("up to 400 mg", b17.caffeine_limit({}))
        self.assertIn("per kg", b17.caffeine_limit({"weight_kg": 70}))

    def test_onerm(self):
        out = b17.onerm_calc({"weight": 60, "reps": 8})
        self.assertIn("75.2 kg", out)
        with self.assertRaises(ValueError):
            b17.onerm_calc({"weight": 60, "reps": 30})

    def test_plates(self):
        self.assertIn("1x25 + 1x15", b17.plate_loading({"target": 100}))
        self.assertIn("closest exact", b17.plate_loading({"target": 102}))
        with self.assertRaises(ValueError):
            b17.plate_loading({"target": 10})

    def test_cgpa(self):
        self.assertIn("3.53", b17.cgpa_calc({"pairs": "3.2:15 3.8:18"}))
        with self.assertRaises(ValueError):
            b17.cgpa_calc({"pairs": ""})
        with self.assertRaises(ValueError):
            b17.cgpa_calc({"pairs": "5:10"})

    def test_zodiac(self):
        self.assertIn("Taurus", b17.zodiac_sign({"date": "2004-05-16"}))
        self.assertIn("الثور", b17.zodiac_sign({"date": "2004-05-16"}))
        self.assertIn("Capricorn", b17.zodiac_sign({"date": "2000-01-05"}))

    def test_chinese_zodiac(self):
        self.assertIn("Wood Monkey", b17.chinese_zodiac({"year": 2004}))
        self.assertIn("القرد", b17.chinese_zodiac({"year": 2004}))
        with self.assertRaises(ValueError):
            b17.chinese_zodiac({"year": 1850})

    def test_leap(self):
        self.assertIn("not a leap year", b17.leap_year({"year": 2026}))
        self.assertIn("next leap year is 2028", b17.leap_year({"year": 2026}))
        self.assertIn("is a leap year", b17.leap_year({"year": 2028}))
        self.assertIn("not a leap year", b17.leap_year({"year": 1900}))
        self.assertIn("is a leap year", b17.leap_year({"year": 2000}))

    def test_from_dayofyear(self):
        self.assertIn("2026-09-07", b17.date_from_dayofyear({"year": 2026, "day": 250}))
        with self.assertRaises(ValueError):
            b17.date_from_dayofyear({"year": 2026, "day": 400})

    def test_age_days(self):
        out = b17.age_days({"birthdate": "2004-05-16", "_today": True})
        self.assertIn("8242 days", out)
        with self.assertRaises(ValueError):
            b17.age_days({"birthdate": "2030-01-01", "_today": True})

    def test_tip(self):
        out = b17.tip_calc({"bill": 250, "percent": 15, "people": 3})
        self.assertIn("37.5", out)
        self.assertIn("95.83", out)
        self.assertNotIn("per person", b17.tip_calc({"bill": 100}))

    def test_denominations(self):
        self.assertEqual(b17.currency_denominations({"amount": 12750}), "12750 SYP = 2x5000 + 1x2000 + 1x500 + 1x200 + 1x50")
        self.assertIn("in coins", b17.currency_denominations({"amount": 12775}))

    def test_overtime(self):
        self.assertIn("60000", b17.overtime_pay({"salary": 800000, "hours": 12}))

    def test_data_plan(self):
        self.assertIn("2.22 GB/day", b17.data_plan({"gb": 20, "days": 9}))
        self.assertIn("171 MB/day", b17.data_plan({"gb": 5, "days": 30}))

    def test_text_tools(self):
        self.assertIn("uryyb", b17.text_rot13({"text": "hello"}))
        self.assertIn("hello", b17.text_rot13({"text": "uryyb"}))
        self.assertIn("dlrow", b17.text_reverse({"text": "world"}))
        self.assertIn("is a palindrome", b17.text_palindrome({"text": "Madam, I'm Adam"}))
        self.assertIn("not a palindrome", b17.text_palindrome({"text": "hello"}))
        with self.assertRaises(ValueError):
            b17.text_palindrome({"text": "a"})

    def test_epoch(self):
        self.assertIn("2025-12-09 17:06:40 UTC", b17.epoch_convert({"value": "1765300000"}))
        self.assertIn("1796803200", b17.epoch_convert({"value": "2026-12-09 08:00"}))
        with self.assertRaises(ValueError):
            b17.epoch_convert({"value": "tomorrow"})

    def test_cron(self):
        self.assertIn("at 09:00", b17.cron_explain({"expr": "0 9 * * 1"}))
        self.assertIn("Monday", b17.cron_explain({"expr": "0 9 * * 1"}))
        self.assertIn("every 15 minutes", b17.cron_explain({"expr": "*/15 * * * *"}))
        with self.assertRaises(ValueError):
            b17.cron_explain({"expr": "0 9 * *"})
        with self.assertRaises(ValueError):
            b17.cron_explain({"expr": "99 9 * * *"})

    def test_url_parse(self):
        out = b17.url_parse({"url": "https://x.co:8080/a/b?c=1#top"})
        for part in ("scheme https", "host x.co", "port 8080", "path /a/b", "query c=1", "fragment top"):
            self.assertIn(part, out)
        with self.assertRaises(ValueError):
            b17.url_parse({"url": "not a url at all"})

    def test_tiles(self):
        self.assertIn("buy 62", b17.tiles_calc({"length_m": 4, "width_m": 5, "tile_cm": 60}))

    def test_recipe_scale(self):
        out = b17.recipe_scale({"text": "2 cups flour, 1/2 tsp salt, 100 g sugar", "factor": 1.5})
        self.assertIn("3 cups flour", out)
        self.assertIn("¾ tsp salt", out)
        self.assertIn("150 g sugar", out)

    def test_size(self):
        self.assertIn("US 9, UK 8", b17.size_convert({"size": "42", "kind": "shoe", "sex": "men"}))
        self.assertIn("EU 50", b17.size_convert({"size": "L", "kind": "shirt"}))
        with self.assertRaises(ValueError):
            b17.size_convert({"size": "60", "kind": "shoe"})

    def test_dice(self):
        out = b17.dice_roll({"expr": "2d6"})
        total = int(out.rsplit(" = ", 1)[1])
        self.assertTrue(2 <= total <= 12)
        with self.assertRaises(ValueError):
            b17.dice_roll({"expr": "d6"})
        with self.assertRaises(ValueError):
            b17.dice_roll({"expr": "99d6"})

    def test_contrast(self):
        self.assertIn("21", b17.contrast_ratio({"color1": "#000000", "color2": "#ffffff"}))
        self.assertIn("passes AAA", b17.contrast_ratio({"color1": "#000000", "color2": "#ffffff"}))
        self.assertIn("fails AA", b17.contrast_ratio({"color1": "#777777", "color2": "#888888"}))
        with self.assertRaises(ValueError):
            b17.contrast_ratio({"color1": "black", "color2": "#ffffff"})


class Batch17Routes(unittest.TestCase):
    def assertRoutes(self, text, tool):
        r = qa.route(text)
        self.assertIsNotNone(r, text)
        self.assertEqual(r[0], tool, text)

    def test_health_routes(self):
        for p in ("protein for 70 kg", "how much protein should i eat for 70 kg", "كم بروتين بدي بوزن 70"):
            self.assertRoutes(p, "protein.goal")
        self.assertRoutes("how much coffee is safe for 70 kg", "caffeine.limit")
        self.assertRoutes("كم قهوه مسموح باليوم", "caffeine.limit")
        self.assertRoutes("1rm of 60x8", "onerm.calc")
        self.assertRoutes("plates for 100 kg", "plate.loading")
        self.assertEqual(qa.route("protein for 70 kg athlete")[1]["activity"], "athlete")

    def test_date_routes(self):
        self.assertRoutes("zodiac sign for 2004-05-16", "zodiac.sign")
        self.assertRoutes("شو برجي 16-5", "zodiac.sign")
        self.assertEqual(qa.route("شو برجي 16-5")[1], {"date": "2000-05-16"})
        self.assertRoutes("chinese zodiac 2004", "chinese.zodiac")
        self.assertRoutes("is 2026 a leap year", "leap.year")
        self.assertRoutes("2026 سنه كبيسه", "leap.year")
        self.assertRoutes("day 250 of 2026", "date.from_dayofyear")
        self.assertRoutes("عمري بالايام 16-5-2004", "age.days")
        self.assertEqual(qa.route("عمري بالايام 16-5-2004")[1], {"birthdate": "2004-05-16"})

    def test_money_routes(self):
        self.assertRoutes("tip 15% on 250 for 3", "tip.calc")
        self.assertEqual(qa.route("tip 15% on 250 for 3")[1], {"percent": "15", "bill": "250", "people": "3"})
        self.assertRoutes("break down 12750 syp", "currency.denominations")
        self.assertRoutes("صرف 12750 ليره", "currency.denominations")
        self.assertRoutes("overtime 12h on salary 800000", "overtime.pay")
        self.assertRoutes("عندي 20 جيجا وباقي 9 ايام", "data.plan")
        self.assertEqual(qa.route("عندي 20 جيجا وباقي 9 ايام")[1], {"gb": "20", "days": "9"})

    def test_text_and_dev_routes(self):
        self.assertRoutes("rot13 hello", "text.rot13")
        self.assertRoutes("reverse hello world", "text.reverse")
        self.assertRoutes("اعكس كلمه مرحبا", "text.reverse")
        self.assertRoutes("is madam a palindrome", "text.palindrome")
        self.assertRoutes("epoch 1765300000", "epoch.convert")
        self.assertRoutes("epoch of 2026-12-09 08:00", "epoch.convert")
        self.assertRoutes("explain cron 0 9 * * 1", "cron.explain")
        self.assertRoutes("parse url https://x.co:8080/a?b=1", "url.parse")

    def test_practical_routes(self):
        self.assertRoutes("tiles for a 4x5 m tile 60", "tiles.calc")
        self.assertRoutes("بلاط لغرفه 4 في 5", "tiles.calc")
        self.assertEqual(qa.route("tiles for a 4x5 m tile 60")[1], {"length_m": "4", "width_m": "5", "tile_cm": "60"})
        self.assertRoutes("scale recipe 2 cups flour, 100 g sugar x1.5", "recipe.scale")
        self.assertRoutes("size 42 eu in us", "size.convert")
        self.assertRoutes("m shirt in eu", "size.convert")
        self.assertRoutes("roll 2d6", "dice.roll")
        self.assertRoutes("contrast #000000 vs #ffffff", "contrast.ratio")

    def test_end_to_end_answers(self):
        self.assertIn("84-112 g/day", qa.answer("protein for 70 kg"))
        self.assertIn("Taurus", qa.answer("zodiac sign for 2004-05-16"))
        self.assertIn("2x5000", qa.answer("صرف 12750 ليره"))
        self.assertIn("buy 62", qa.answer("tiles for a 4x5 m tile 60"))
        self.assertIsNone(qa.answer("day 400 of 2026"))  # ValueError -> clean brain handoff

    def test_misroute_regression(self):
        for p in ("age in days", "size 42", "roll", "tip on 250", "contrast #000 #fff", "صرف 500",
                  "cgpa of nothing", "chinese zodiac", "zodiac sign", "reverse", "protein bar",
                  "how much protein is in an egg"):
            self.assertIsNone(qa.route(p), p)


if __name__ == "__main__":
    unittest.main()
