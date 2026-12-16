"""Batch 26 (TEACHING-BRAIN round 4): teach the brain the 25 b25 tools the way b22
taught the b21 tools - planner reachability, arg aliases, near-miss names, the
everyday-tools sentence, self-knowledge lines, Arabic failure lines, and family
distinctions. Deterministic; no model calls.
"""
import sys
import unittest

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import answer_tools, brain, chat_actions, quick_answers, self_knowledge  # noqa: E402
from app.answer_tools_b25 import TOOLS as B25_TOOLS  # noqa: E402

B25 = tuple(B25_TOOLS)


class TestPlannerReachability(unittest.TestCase):
    def test_b25_tools_in_answer_registry(self):
        # item 1: the b25 tools live in the shared answer registry.
        for tool in B25:
            self.assertIn(tool, answer_tools.TOOLS, tool)

    def test_b25_tools_in_chat_actions(self):
        # item 2: the planner's catalog sees and validates them.
        for tool in B25:
            self.assertIn(tool, chat_actions.TOOLS, tool)
            self.assertTrue(chat_actions.valid({"tool": tool, "args": {}}), tool)

    def test_every_quick_route_is_planner_reachable(self):
        # item 14 (b22) still holds after the b25 growth.
        for name in quick_answers._TOOLS:
            if name in ("calc", "special", "smalltalk", "misc.quick", "self.fact"):
                continue  # internal quick-only handlers, not planner tools
            self.assertIn(name, answer_tools.TOOLS, name)

    def test_end_to_end_run(self):
        # item 1: a planner call executes through the shared runner.
        self.assertIn("87.5% pure", answer_tools.run("gold.karat", {"karat": 21}))
        self.assertIn("1200 W", answer_tools.run("heater.watts", {"area_m2": 12}))


class TestAliasesAndArgs(unittest.TestCase):
    def test_name_aliases_resolve(self):
        # item 4: near-miss names the model may emit resolve to the b25 tools.
        for alias, real in (("pregnancy.calc", "pregnancy.week"), ("gold.price", "gold.karat"),
                            ("generator.runtime", "generator.fuel"), ("heater.size", "heater.watts"),
                            ("tank.volume", "tank.calc"), ("concrete.calc", "concrete.mix"),
                            ("blocks.calc", "blocks.wall"), ("solar.roi", "solar.payback"),
                            ("battery.charge_time", "battery.charge"), ("meeting.time", "meeting.overlap"),
                            ("date.quarter_of", "date.quarter"), ("cron.next_runs", "cron.next"),
                            ("quran.khatma", "quran.plan"), ("pet.feeding", "pet.food"),
                            ("meat.temp", "meat.doneness"), ("baking.pan", "pan.convert"),
                            ("pasta.ratio", "pasta.water"), ("starter.feed", "sourdough.feed"),
                            ("video.filesize", "video.size"), ("print.dpi", "print.size"),
                            ("tempo.delay", "bpm.delay"), ("dice.odds", "probability.dice"),
                            ("calling.code", "dial.code"), ("habit.savings", "quit.savings")):
            # the pipeline: canonical_name passes the alias through, then TOOL_ALIASES resolves it (brain.py normalize order).
            canon = brain.canonical_name(alias, chat_actions.TOOLS, chat_actions.API_OPS)
            self.assertEqual(brain.TOOL_ALIASES.get(canon, canon), real, alias)

    def test_alias_targets_are_real(self):
        # item 4: no alias points at a name that does not exist.
        for alias, real in brain.TOOL_ALIASES.items():
            self.assertIn(real, set(chat_actions.TOOLS) | set(chat_actions.API_OPS), alias)

    def test_arg_aliases(self):
        # item 3: the model's favourite arg names map to the real ones.
        cases = (
            ("pregnancy.week", {"last_period": "2026-08-01"}, "lmp"),
            ("gold.karat", {"carat": 21, "price": 75}, "price24"),
            ("generator.fuel", {"fuel": 20, "load": 800}, "load_w"),
            ("load.calc", {"watts": "150,60", "capacity": 1500}, "capacity_w"),
            ("tank.calc", {"length": 100, "width": 50, "height": 60}, "height_cm"),
            ("battery.charge", {"capacity": 100, "current": 10}, "amps"),
            ("pet.food", {"weight": 10, "animal": "dog"}, "kind"),
            ("video.size", {"duration": 10, "bitrate": 8}, "mbps"),
            ("quit.savings", {"daily": 5, "quit_date": "2026-01-01"}, "since"),
            ("dial.code", {"country_name": "germany"}, "country"),
        )
        for tool, args, real_key in cases:
            out = brain.normalize_live_args(tool, dict(args))
            self.assertIn(real_key, out, (tool, args))


class TestPromptTeaching(unittest.TestCase):
    def test_system_sentence_names_new_families(self):
        # item 6: the everyday-tools sentence teaches the b25 families.
        from app import phone_nl
        for fragment in ("generator fuel", "water tanks", "heater sizing", "solar sizing and payback",
                         "pasta, pans, sourdough, meat temps", "construction (concrete, blocks)",
                         "pregnancy weeks", "Quran reading plans", "calling codes", "dice odds",
                         "video and print sizes", "quit savings", "pet age and food"):
            self.assertIn(fragment, phone_nl._SYSTEM)

    def test_composed_prompt_size(self):
        # item 25: 19872 measured on this branch; the budget is 20000. The sentence
        # extension cost 253 chars; no new few-shot examples were added to stay inside it.
        from app import phone_nl
        self.assertLess(len(phone_nl._SYSTEM + brain.now_line()), 20000)

    def test_self_knowledge_pairs(self):
        # item 8: the family fact lines name the new capabilities in both languages and route.
        for key, en_frag, ar_frag in (
                ("health_tools", "pregnancy-week", "أسابيع الحمل"),
                ("money_tools", "gold karat", "عيار الذهب"),
                ("fun_tools", "dice odds", "احتمالاته"),
                ("home_tools", "generator fuel", "مازوت المولدة"),
                ("kitchen_tools", "sourdough feeding", "الخميرة البلدية")):
            en, ar = self_knowledge._STATIC[key]
            self.assertIn(en_frag, en, key)
            self.assertIn(ar_frag, ar, key)
        self.assertIn("المولدة", quick_answers.answer("شو ادوات البيت عندك"))
        self.assertIn("البلدية", quick_answers.answer("شو ادوات المطبخ عندك"))

    def test_ar_failure_lines(self):
        # item 12: the b25 tools' failure messages localize on telegram.
        import app.telegram_channel as tg
        for en, ar_frag in (("karat must be one of 8, 9, 10, 14, 18, 21, 22, 24", "العيار"),
                            ("items must list watts, like 150,60,800", "الواطات"),
                            ("shape must be round or square", "الشكل"),
                            ("country not in the table", "الدولة"),
                            ("bad cron field x", "كرون"),
                            ("date must be in the future", "المستقبل"),
                            ("use 1-12 dice with 2-100 sides", "نرد"),
                            ("offsets must be between -14 and +14", "الفروقات")):
            self.assertIn(ar_frag, tg.localize_reply(en, True), en)


class TestFamilyDistinctions(unittest.TestCase):
    """Items 9-24: near-neighbor tools stay distinct; each question routes to its own tool."""

    def test_battery_charge_vs_backup(self):
        # item 9: charging time vs runtime.
        self.assertEqual(quick_answers.route("charge 100 ah at 10 a")[0], "battery.charge")
        self.assertEqual(quick_answers.route("backup 1000 wh load 200 w")[0], "battery.backup")

    def test_solar_payback_vs_panels(self):
        # item 10: money back vs panel count.
        self.assertEqual(quick_answers.route("solar payback 3000 cost 100 kwh at 0.5")[0], "solar.payback")
        self.assertEqual(quick_answers.route("solar for 3000 wh day")[0], "solar.panels")

    def test_pet_food_vs_age(self):
        # item 11: feeding vs age.
        self.assertEqual(quick_answers.route("dog food 10 kg")[0], "pet.food")
        self.assertEqual(quick_answers.route("dog age 5")[0], "pet.age")

    def test_cron_next_vs_explain(self):
        # item 12: run times vs explanation.
        self.assertEqual(quick_answers.route("cron next 0 9 * * 0")[0], "cron.next")
        r = quick_answers.route("explain cron 0 9 * * 0")
        self.assertIsNotNone(r)
        self.assertEqual(r[0], "cron.explain")

    def test_meeting_overlap_vs_tz(self):
        # item 13: two-zone overlap vs single conversion.
        self.assertEqual(quick_answers.route("meeting overlap utc 3 utc -5")[0], "meeting.overlap")
        self.assertIn("tz.convert", answer_tools.TOOLS)

    def test_probability_vs_roll(self):
        # item 14: odds vs one roll.
        self.assertEqual(quick_answers.route("chance 2d6 at least 8")[0], "probability.dice")
        self.assertEqual(quick_answers.route("roll 2d6")[0], "dice.roll")

    def test_quit_savings_vs_savings_goal(self):
        # item 15: habit savings vs goal plan.
        self.assertEqual(quick_answers.route("quit savings 5 per day since 2026-01-01")[0], "quit.savings")
        self.assertIn("savings.goal", answer_tools.TOOLS)

    def test_pregnancy_vs_due_date(self):
        # item 16: week estimate vs generic due date.
        self.assertEqual(quick_answers.route("pregnant since 2026-08-01")[0], "pregnancy.week")
        self.assertIn("due_date.calc", answer_tools.TOOLS)

    def test_heater_vs_ac(self):
        # item 17: heating watts vs AC btu.
        self.assertEqual(quick_answers.route("heater for 12 m2")[0], "heater.watts")
        self.assertEqual(quick_answers.route("ac for 12 m2")[0], "btu.ac")

    def test_tank_vs_geometry(self):
        # item 18: named tank math stays out of generic geometry.
        self.assertEqual(quick_answers.route("tank 100 x 50 x 60 cm")[0], "tank.calc")
        self.assertIn("geometry.calc", answer_tools.TOOLS)

    def test_dial_vs_phone_info(self):
        # item 19: country code lookup vs parsing a number.
        self.assertEqual(quick_answers.route("calling code for germany")[0], "dial.code")
        self.assertIn("phone.info", answer_tools.TOOLS)

    def test_kitchen_new_vs_cooking_convert(self):
        # item 20: pasta/pan/sourdough/meat questions route to their own tools.
        self.assertEqual(quick_answers.route("pasta 250 g")[0], "pasta.water")
        self.assertEqual(quick_answers.route("pan 20 cm round")[0], "pan.convert")
        self.assertEqual(quick_answers.route("sourdough feed 50 g")[0], "sourdough.feed")
        self.assertEqual(quick_answers.route("doneness chicken")[0], "meat.doneness")
        self.assertIn("cooking.convert", answer_tools.TOOLS)

    def test_print_vs_ppi(self):
        # item 21: print size at a dpi vs screen density.
        self.assertEqual(quick_answers.route("print 3000 x 2000 px")[0], "print.size")
        self.assertIn("screen.ppi", answer_tools.TOOLS)

    def test_video_size_vs_download_time(self):
        # item 22: file size from bitrate vs download duration.
        self.assertEqual(quick_answers.route("video 10 min at 8 mbps")[0], "video.size")
        self.assertIn("data.download_time", answer_tools.TOOLS)

    def test_quran_plan_vs_wiki(self):
        # item 23: reading plan vs encyclopedia.
        self.assertEqual(quick_answers.route("quran by 2027-02-01")[0], "quran.plan")
        self.assertIn("wiki.summary", answer_tools.TOOLS)

    def test_gold_vs_fx(self):
        # item 24: karat purity vs currency conversion.
        self.assertEqual(quick_answers.route("gold 21k")[0], "gold.karat")
        self.assertIn("fx.rate", answer_tools.TOOLS)

    def test_load_vs_electricity_cost(self):
        # item 25: total watts vs running cost.
        self.assertEqual(quick_answers.route("load 150,60,800 w")[0], "load.calc")
        self.assertIn("electricity.cost", answer_tools.TOOLS)


if __name__ == "__main__":
    unittest.main()
