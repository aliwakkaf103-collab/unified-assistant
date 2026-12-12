"""Batch 24 (MY-SUGGESTIONS round 3): failure honesty for the b21 failure shapes,
29 new tool mappings (b21 everyday tools + older unrouted ones), repeat guard on
the quick path, suppression markers. 25 items, deterministic, no model calls.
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

NEW_TOOLS = ("watt.amps", "btu.ac", "battery.backup", "solar.panels", "dough.hydration", "yeast.convert",
             "coffee.ratio", "oven.temp", "rice.water", "race.predict", "age.planets", "color.mix",
             "screen.ppi", "tv.distance", "fraction.simplify", "amort.table", "ring.size", "grade.letter",
             "text.caesar", "qibla.direction", "zodiac.sign", "chinese.zodiac", "moon.phase",
             "overtime.pay", "unit.price", "plate.loading", "protein.goal", "steps.convert", "word.goal")

B21_FAILURES_EN = (
    "kind must be instant, dry or fresh", "unit must be c, f or gas", "score must be win, draw or loss",
    "use a note like a4 or c#3", "kind must be white or brown", "kind must be dog or cat",
    "use 6-digit hex colors like ff8800", "circumference out of the usual ring range",
    "months must be 480 or less", "percent must be 0-100", "text too long (60 max)",
    "give 1-40 latin letters", "no latin letters to spell",
)

B22_FAILURES_AR = (
    "نوع الخميرة لازم يكون فورية أو ناشفة أو طازجة", "وحدة الحرارة لازم تكون مئوية أو فهرنهايت أو غاز مارك",
    "النتيجة لازم تكون فوز أو تعادل أو خسارة", "استعمل اسم نوتة مثل a4 أو c#3",
    "نوع الرز لازم يكون أبيض أو أسمر", "النوع لازم يكون كلب أو قط",
    "استعمل ألوان هكس من 6 خانات مثل ff8800", "المحيط برّا مجال مقاسات الخواتم المعتاد",
    "عدد الأشهر لازم يكون 480 أو أقل", "النسبة لازم تكون بين 0 و 100",
)


class TestFailureHonesty(unittest.TestCase):
    def test_b21_en_failure_shapes_blocked(self):
        # item 1: probed on b23 - none of these matched _FAILURE_RE before this batch.
        for line in B21_FAILURES_EN:
            for tool in NEW_TOOLS:
                self.assertEqual(suggestions.for_answer(tool, line, ar=False), "", (tool, line))

    def test_b22_ar_failure_shapes_blocked(self):
        # item 2: the localized failure lines from telegram's fallbacks.
        for line in B22_FAILURES_AR:
            for tool in NEW_TOOLS:
                self.assertEqual(suggestions.for_answer(tool, line, ar=True), "", (tool, line))

    def test_success_still_gets_offer(self):
        # item 3: genuine answers keep their offers.
        self.assertEqual(suggestions.for_answer("watt.amps", "1000 W at 220 V = 4.55 A", ar=False),
                         "Want the electricity cost of running it?")
        self.assertEqual(suggestions.for_answer("oven.temp", "180 C = 356 F = gas mark 4", ar=True),
                         "بدك تحول مقياس طبخ كمان؟")


class TestNewMappings(unittest.TestCase):
    def test_exact_wording(self):
        # items 4-21: exact approved wording, both languages.
        expected = {
            "watt.amps": ("Want the electricity cost of running it?", "بدك تحسب كلفة الكهربا لتشغيله؟"),
            "btu.ac": ("Want the electricity cost of running it?", "بدك تحسب كلفة الكهربا لتشغيله؟"),
            "battery.backup": ("Want to size solar panels to charge it?", "بدك تحدد ألواح شمسية لشحنها؟"),
            "solar.panels": ("Want battery backup for the night?", "بدك بطارية احتياطية لليل؟"),
            "dough.hydration": ("Want the baking temperature too?", "بدك حرارة الفرن للخبز كمان؟"),
            "yeast.convert": ("Want the dough hydration with it?", "بدك ترطيب العجينة معها؟"),
            "coffee.ratio": ("Want your safe daily caffeine limit?", "بدك حد الكافيين الآمن باليوم؟"),
            "oven.temp": ("Want a cooking measure converted too?", "بدك تحول مقياس طبخ كمان؟"),
            "rice.water": ("Want to scale the recipe up or down?", "بدك تكبر أو تصغر الوصفة؟"),
            "race.predict": ("Want the pace per km too?", "بدك وتيرة الكيلو كمان؟"),
            "age.planets": ("Want your exact age in days too?", "بدك عمرك بالأيام كمان؟"),
            "color.mix": ("Want the contrast ratio of the mix?", "بدك نسبة تباين الخليط؟"),
            "screen.ppi": ("Want the right viewing distance too?", "بدك مسافة المشاهدة الصح كمان؟"),
            "tv.distance": ("Want the pixel density at that size?", "بدك كثافة البكسل بهالحجم؟"),
            "fraction.simplify": ("Want it as a percentage too?", "بدك ياها نسبة مئوية كمان؟"),
            "amort.table": ("Want just the monthly payment figure?", "بدك بس رقم القسط الشهري؟"),
            "ring.size": ("Want shoe or shirt sizes too?", "بدك مقاسات أحذية أو قمصان كمان؟"),
            "grade.letter": ("Want the grade you need on the final?", "بدك العلامة اللي بدك ياها بالفاينل؟"),
            "text.caesar": ("Want ROT13 instead?", "بدك ROT13 بدالها؟"),
            "qibla.direction": ("Want today's prayer times too?", "بدك مواقيت الصلاة لليوم كمان؟"),
            "zodiac.sign": ("Want your Chinese zodiac too?", "بدك برجك الصيني كمان؟"),
            "chinese.zodiac": ("Want your Western zodiac too?", "بدك برجك الغربي كمان؟"),
            "moon.phase": ("Want sunrise and sunset too?", "بدك الشروق والغروب كمان؟"),
            "overtime.pay": ("Want that as a monthly rate?", "بدك ياها راتب شهري؟"),
            "unit.price": ("Want the discount math too?", "بدك حساب الخصم كمان؟"),
            "plate.loading": ("Want your one-rep max too?", "بدك الـ one-rep max تبعك كمان؟"),
            "protein.goal": ("Want your daily water target too?", "بدك هدف المي اليومي كمان؟"),
            "steps.convert": ("Want your pace from that too?", "بدك وتيرتك منها كمان؟"),
            "word.goal": ("Want the reading time for a text too?", "بدك وقت قراءة نص كمان؟"),
        }
        for tool, pair in expected.items():
            self.assertEqual(suggestions.SUGGEST_AFTER.get(tool), pair, tool)

    def test_offer_length_cap(self):
        # item 24: every new offer stays within the cap in both languages.
        for tool in NEW_TOOLS:
            for offer in suggestions.SUGGEST_AFTER[tool]:
                self.assertLessEqual(len(offer), suggestions.OFFER_MAX, (tool, offer))


class TestRepeatGuardQuickPath(unittest.TestCase):
    def test_repeat_offer_dropped(self):
        # item 22: the same question twice in a row offers once (quick path now takes last_offer).
        first = quick_answers.answer("what time is it in london")
        offer = suggestions.last_offer_of(first)
        self.assertTrue(offer)
        self.assertEqual(suggestions.for_answer("time.world", "London: 10:00", ar=False, last_offer=offer), "")

    def test_answer_signature_accepts_last_offer(self):
        # item 22: answer() threads it through; a different last offer does not suppress.
        first = quick_answers.answer("what time is it in london")
        offer = suggestions.last_offer_of(first)
        other = suggestions.suggestion_for("weather.now", ar=False)
        self.assertNotEqual(offer, other)
        self.assertEqual(suggestions.for_answer("time.world", "London: 10:00", ar=False, last_offer=other), offer)


class TestSuppressionMarkers(unittest.TestCase):
    def test_amort_payment_already_shown(self):
        # item 23: the amortization answer already prints the monthly payment.
        out = "loan 10000 at 12%/yr for 12 months: payment 888.49/mo, total 10661.9, interest 661.85"
        self.assertEqual(suggestions.for_answer("amort.table", out, ar=False), "")


class TestDrift(unittest.TestCase):
    def test_every_key_and_target_real(self):
        # item 24: drift pins extended over all new entries.
        import inspect

        from app import chat_actions, live_tools

        registry = set(quick_answers._TOOLS) | set(chat_actions.TOOLS) | set(chat_actions.API_OPS)
        registry |= {n.replace("_", ".") for n, f in inspect.getmembers(live_tools, inspect.isfunction)}
        registry.add("web.search")
        for tool in suggestions.SUGGEST_AFTER:
            self.assertIn(tool, registry, tool)
        for tool, target in suggestions.SUGGEST_TARGET.items():
            self.assertIn(tool, suggestions.SUGGEST_AFTER, tool)
            self.assertIn(target, registry, (tool, target))

    def test_targets_for_new_tools(self):
        expected = {
            "watt.amps": "electricity.cost", "btu.ac": "electricity.cost",
            "battery.backup": "solar.panels", "solar.panels": "battery.backup",
            "dough.hydration": "oven.temp", "yeast.convert": "dough.hydration",
            "coffee.ratio": "caffeine.limit", "oven.temp": "cooking.convert",
            "rice.water": "recipe.scale", "race.predict": "pace.calc", "age.planets": "age.calc",
            "color.mix": "contrast.ratio", "screen.ppi": "tv.distance", "tv.distance": "screen.ppi",
            "fraction.simplify": "percent.calc", "amort.table": "loan.payment",
            "ring.size": "size.convert", "grade.letter": "grade.needed", "text.caesar": "text.rot13",
            "qibla.direction": "prayer.times", "zodiac.sign": "chinese.zodiac",
            "chinese.zodiac": "zodiac.sign", "moon.phase": "sun.times",
            "overtime.pay": "salary.convert", "unit.price": "discount.calc",
            "plate.loading": "onerm.calc", "protein.goal": "water.intake",
            "steps.convert": "pace.calc", "word.goal": "reading.time",
        }
        for tool, target in expected.items():
            self.assertEqual(suggestions.SUGGEST_TARGET.get(tool), target, tool)


if __name__ == "__main__":
    unittest.main()
