"""Batch 21 (TOOLS round 3): 25 pure deterministic tools, new domains.
One answer pin + route pin per tool; ValueError -> None handoff pins.
Names cross-checked against the full registry (238 tools) - zero collisions.
"""
import sys
import unittest

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import quick_answers as q  # noqa: E402


class TestBatch21Tools(unittest.TestCase):
    def test_watt_amps(self):
        self.assertTrue(q.answer("amps for 1000 w").startswith("1000 W at 220 V = 4.55 A"))  # batch 24: offer line may follow
        self.assertTrue(q.answer("watts for 5 a at 220 v").startswith("5 A at 220 V = 1100 W"))  # batch 24: offer line may follow
        self.assertTrue(q.answer("كم امبير 1000 واط").startswith("1000 W at 220 V = 4.55 A"))  # batch 24: offer line may follow

    def test_battery_backup(self):
        self.assertIn("4.2 hours", q.answer("backup 1000 wh load 200 w"))
        self.assertIn("85% inverter efficiency", q.answer("بطاريه 1000 واط ساعه وحمل 200 واط"))

    def test_solar_panels(self):
        self.assertIn("890 W", q.answer("solar for 3000 wh day"))
        self.assertIn("الواح لـ 3000 واط ساعه باليوم" and "890 W", q.answer("الواح لـ 3000 واط ساعه باليوم"))

    def test_btu_ac(self):
        self.assertIn("12000 BTU", q.answer("ac for 20 m2"))
        self.assertIn("12000 BTU", q.answer("مكيف لغرفه 20 متر"))

    def test_coffee_ratio(self):
        self.assertTrue(q.answer("coffee 20 g").startswith("20 g coffee at 1:15: 300 g (ml) water"))  # batch 24: offer line may follow
        self.assertTrue(q.answer("قهوه 20 غرام").startswith("20 g coffee at 1:15: 300 g (ml) water"))  # batch 24: offer line may follow

    def test_dough_hydration(self):
        self.assertIn("water 325 g", q.answer("dough 500 g flour"))
        self.assertIn("water 325 g", q.answer("عجينه 500 غرام طحين"))

    def test_yeast_convert(self):
        self.assertIn("9.3 g active dry", q.answer("yeast 7 g instant"))
        self.assertIn("9.3 g active dry", q.answer("خميره 7 غرام فوريه"))

    def test_oven_temp(self):
        self.assertTrue(q.answer("oven 180 c").startswith("180 C = 356 F = gas mark 4"))  # batch 24: offer line may follow
        self.assertTrue(q.answer("oven gas 4").startswith("177 C = 350 F = gas mark 4"))  # batch 24: offer line may follow
        self.assertTrue(q.answer("فرن 180 مئويه").startswith("180 C = 356 F = gas mark 4"))  # batch 24: offer line may follow

    def test_rice_water(self):
        self.assertIn("3 cups water", q.answer("rice 2 cups"))
        self.assertIn("4.5 cups water", q.answer("rice 2 cups brown"))
        self.assertIn("3 cups water", q.answer("رز 2 كاسات ابيض"))

    def test_race_predict(self):
        self.assertIn("228.9 min", q.answer("predict 42 km from 10 km in 50 min"))

    def test_elo_calc(self):
        self.assertIn("1520.5", q.answer("elo 1500 vs 1600 win"))

    def test_note_freq(self):
        self.assertIn("440 Hz", q.answer("note a4"))
        self.assertIn("261.63 Hz", q.answer("note c4"))

    def test_pet_age(self):
        self.assertIn("29 human years", q.answer("dog age 3"))
        self.assertIn("28 human years", q.answer("cat age 3"))

    def test_age_planets(self):
        self.assertIn("mercury 91.3", q.answer("age 22 on planets"))
        self.assertIn("mercury 91.3", q.answer("عمري 22 على الكواكب"))

    def test_text_spell(self):
        self.assertEqual(q.answer("spell ali"), "Alfa Lima India")

    def test_text_caesar(self):
        self.assertTrue(q.answer("caesar 3 hello").startswith("shift 3: khoor"))  # batch 24: offer line may follow

    def test_text_binary(self):
        self.assertEqual(q.answer("binary hi"), "text -> binary: 01101000 01101001")
        self.assertEqual(q.answer("binary 01101000 01101001"), "binary -> text: hi")

    def test_color_mix(self):
        self.assertIn("#7f007f", q.answer("mix #ff0000 #0000ff"))

    def test_screen_ppi(self):
        self.assertIn("92 PPI", q.answer("ppi 1920x1080 at 24 in"))

    def test_aspect_ratio(self):
        self.assertIn("16:9", q.answer("ratio 1920x1080"))
        self.assertIn("height is 720", q.answer("ratio 1920x1080 width 1280"))

    def test_fraction_simplify(self):
        self.assertTrue(q.answer("simplify 12/18").startswith("12/18 = 2/3 (0.6667)"))  # batch 24: offer line may follow
        self.assertTrue(q.answer("بسط 12/18").startswith("12/18 = 2/3 (0.6667)"))  # batch 24: offer line may follow

    def test_amort_table(self):
        out = q.answer("amortize 10000 at 12 % for 12 months")
        self.assertIn("888.49/mo", out)
        self.assertIn("interest 661.85", out)

    def test_ring_size(self):
        self.assertIn("US size about 7", q.answer("ring size 55 mm"))
        self.assertIn("US size about 7", q.answer("مقاس خاتم 55 ملم"))

    def test_tv_distance(self):
        self.assertIn("1.7-2.5 m", q.answer("tv distance 55 in"))
        self.assertIn("1.7-2.5 m", q.answer("مسافه تلفزيون 55 انش"))

    def test_grade_letter(self):
        self.assertTrue(q.answer("grade 85 %").startswith("85% = B (standard 90/80/70/60 scale)"))  # batch 24: offer line may follow

    def test_bad_input_falls_back_to_brain(self):
        # contract: ValueError inside a tool -> answer() is None (clean brain handoff).
        self.assertIsNone(q.answer("yeast 7 g compressed"))
        self.assertIsNone(q.answer("elo 1500 vs 1600 maybe"))
        self.assertIsNone(q.answer("note h4"))
        self.assertIsNone(q.answer("grade 120 %"))
        self.assertIsNone(q.answer("ring size 10 mm"))

    def test_registry_growth(self):
        # 25 new names registered; all callable through the registry.
        new = ("watt.amps", "battery.backup", "solar.panels", "btu.ac", "coffee.ratio", "dough.hydration",
               "yeast.convert", "oven.temp", "rice.water", "race.predict", "elo.calc", "note.freq",
               "pet.age", "age.planets", "text.spell", "text.caesar", "text.binary", "color.mix",
               "screen.ppi", "aspect.ratio", "fraction.simplify", "amort.table", "ring.size",
               "tv.distance", "grade.letter")
        for name in new:
            self.assertIn(name, q._TOOLS, name)


if __name__ == "__main__":
    unittest.main()
