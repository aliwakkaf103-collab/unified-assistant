"""Batch 22 (TEACHING-BRAIN round 3): the b21 everyday tools + news.headlines join the
planner catalog; families, aliases, arg aliases, examples, self-knowledge and AR failure
lines teach the brain to route to them instead of improvising. 25 items, deterministic.
"""
import sys
import unittest

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import answer_tools, brain, brain_catalog, chat_actions, quick_answers, self_knowledge  # noqa: E402

B21 = ("watt.amps", "battery.backup", "solar.panels", "btu.ac", "coffee.ratio", "dough.hydration",
       "yeast.convert", "oven.temp", "rice.water", "race.predict", "elo.calc", "note.freq",
       "pet.age", "age.planets", "text.spell", "text.caesar", "text.binary", "color.mix",
       "screen.ppi", "aspect.ratio", "fraction.simplify", "amort.table", "ring.size",
       "tv.distance", "grade.letter")
NEW_FAMS = ("watt", "battery", "solar", "btu", "coffee", "dough", "yeast", "oven", "rice",
            "race", "elo", "note", "pet", "amort", "ring", "tv", "screen", "aspect", "fraction")


class TestPlannerReachability(unittest.TestCase):
    def test_b21_tools_in_answer_registry(self):
        # items 1+2: verified quick-only before this batch (26 names).
        for tool in B21 + ("news.headlines",):
            self.assertIn(tool, answer_tools.TOOLS, tool)

    def test_b21_tools_in_chat_actions(self):
        # item 1: the planner's catalog sees them now.
        for tool in B21 + ("news.headlines",):
            self.assertIn(tool, chat_actions.TOOLS, tool)

    def test_every_quick_route_is_planner_reachable(self):
        # item 14: quick_answers route names and the planner registry never disagree.
        for name in quick_answers._TOOLS:
            if name in ("calc", "special", "smalltalk", "misc.quick", "self.fact"):
                continue  # internal quick-only handlers, not planner tools
            self.assertIn(name, answer_tools.TOOLS, name)

    def test_end_to_end_run(self):
        # item 11: a planner call executes through the shared runner.
        self.assertTrue(answer_tools.run("watt.amps", {"watts": 1000}).startswith("1000 W"))
        self.assertIn("12000 BTU", answer_tools.run("btu.ac", {"area_m2": 20}))


class TestFamilyTeaching(unittest.TestCase):
    def test_family_purposes_exist(self):
        # item 3: every new family has a /tools purpose line.
        for fam in NEW_FAMS:
            self.assertIn(fam, brain_catalog.FAMILY_PURPOSE, fam)
            self.assertTrue(brain_catalog.FAMILY_PURPOSE[fam].strip())

    def test_no_dead_families(self):
        # items 3+8: the b18 contract still holds after the growth.
        live = {brain_catalog.family_of(t) for t in chat_actions.TOOLS if t != "api"}
        live |= {op.split(".")[0] for op in chat_actions.API_OPS}
        live.add("api")
        dead = set(brain_catalog.FAMILY_PURPOSE) - live
        self.assertEqual(dead, set(), f"dead families: {dead}")

    def test_slim_entries_carry_arg_names(self):
        # item 4: every new tool appears as name(arg,...) in the slim prompt.
        slim = brain_catalog.slim_tools_prompt(chat_actions.TOOLS, chat_actions.API_OPS)
        for tool in ("watt: amps(watts", "btu: ac(area_m2)", "dough: hydration(flour_g", "elo: calc(rating"):  # batch 25: prefix once per family line
            self.assertIn(tool, slim)

    def test_composed_prompt_size(self):
        # item 7: 19619 measured after b25 (201 tools, prefix-compacted catalog); the budget is 20000.
        from app import phone_nl
        composed = len(phone_nl._SYSTEM + brain.now_line())
        self.assertLess(composed, 20000)


class TestAliasesAndFuzzy(unittest.TestCase):
    def test_bare_name_aliases(self):
        # item 4: bare names the model reaches for.
        for alias, real in (("amps", "watt.amps"), ("battery", "battery.backup"), ("ac", "btu.ac"),
                            ("coffee", "coffee.ratio"), ("dough", "dough.hydration"), ("elo", "elo.calc"),
                            ("oven", "oven.temp"), ("rice", "rice.water"), ("ppi", "screen.ppi"),
                            ("fraction", "fraction.simplify"), ("amortize", "amort.table"), ("tv", "tv.distance")):
            self.assertEqual(brain.TOOL_ALIASES.get(alias), real, alias)

    def test_fuzzy_canonical_names(self):
        # item 9: near-miss typos resolve; ambiguous ones stay untouched.
        self.assertEqual(brain.canonical_name("watt.amp", chat_actions.TOOLS, chat_actions.API_OPS), "watt.amps")
        self.assertEqual(brain.canonical_name("solar.panel", chat_actions.TOOLS, chat_actions.API_OPS), "solar.panels")
        self.assertEqual(brain.canonical_name("completely.unknown", chat_actions.TOOLS, chat_actions.API_OPS), "completely.unknown")

    def test_arg_aliases(self):
        # item 4: the model's favourite arg names map to the real ones.
        self.assertEqual(brain.normalize_live_args("btu.ac", {"area": "20"}).get("area_m2"), "20")
        self.assertEqual(brain.normalize_live_args("watt.amps", {"power": "1000"}).get("watts"), "1000")
        self.assertEqual(brain.normalize_live_args("elo.calc", {"mine": "1500"}).get("rating"), "1500")
        self.assertEqual(brain.normalize_live_args("fraction.simplify", {"numerator": "12"}).get("num"), "12")


class TestPromptTeaching(unittest.TestCase):
    def test_examples_teach_new_tools(self):
        # item 5: few-shot lines route electricity/kitchen/games questions to the tools.
        for fragment in ("watt.amps", "dough.hydration", "btu.ac", "elo.calc"):
            self.assertIn(f'"tool":"{fragment}"', brain.EXAMPLES)

    def test_system_sentence_names_new_families(self):
        # item 6: the everyday-tools sentence teaches the new families.
        from app import phone_nl
        self.assertIn("home and utilities", phone_nl._SYSTEM)  # batch 26 reworded the sentence to cover the b25 families
        self.assertIn("kitchen math", phone_nl._SYSTEM)

    def test_self_knowledge_pairs(self):
        # item 8: the new fact lines exist in both languages and route.
        for key in ("home_tools", "kitchen_tools"):
            en, ar = self_knowledge._STATIC[key]
            self.assertTrue(en and ar, key)
        self.assertIn("مكيف", quick_answers.answer("شو ادوات البيت عندك"))
        self.assertIn("المطبخ" or "القهوة", quick_answers.answer("شو ادوات المطبخ عندك"))

    def test_ar_failure_lines(self):
        # item 12: the new tools' failure messages localize on telegram.
        import app.telegram_channel as tg
        for en, ar_frag in (("kind must be instant, dry or fresh", "الخميرة"),
                            ("score must be win, draw or loss", "فوز"),
                            ("use a note like a4 or c#3", "نوتة"),
                            ("percent must be 0-100", "النسبة")):
            self.assertIn(ar_frag, tg.localize_reply(en, True), en)


class TestDisambiguation(unittest.TestCase):
    def test_age_family_split(self):
        # item 16: three age tools stay distinct.
        self.assertEqual(quick_answers.route("age 22 on planets")[0], "age.planets")
        self.assertIn("age.calc", answer_tools.TOOLS)
        self.assertIn("age.days", answer_tools.TOOLS)

    def test_grade_family_split(self):
        # item 17.
        self.assertEqual(quick_answers.route("grade 85 %")[0], "grade.letter")
        self.assertIn("grade.needed", answer_tools.TOOLS)
        self.assertIn("gpa.calc", answer_tools.TOOLS)

    def test_amort_vs_loan(self):
        # item 19: schedule vs single payment.
        self.assertEqual(quick_answers.route("amortize 10000 at 12 % for 12 months")[0], "amort.table")
        self.assertIn("loan.payment", answer_tools.TOOLS)

    def test_oven_vs_cooking_convert(self):
        # item 21: gas-mark questions go to oven.temp.
        self.assertEqual(quick_answers.route("oven 180 c")[0], "oven.temp")
        self.assertIn("cooking.convert", answer_tools.TOOLS)

    def test_ar_dialect_pack(self):
        # item 23: dialect phrasings route (quick path pins).
        for text, tool in (("مكيف لغرفه 20 متر", "btu.ac"), ("فرن 180 مئويه", "oven.temp"),
                           ("رز 2 كاسات ابيض", "rice.water"), ("خميره 7 غرام فوريه", "yeast.convert"),
                           ("عمري 22 على الكواكب", "age.planets"), ("كم امبير 1000 واط", "watt.amps"),
                           ("بطاريه 1000 واط ساعه وحمل 200 واط", "battery.backup"),
                           ("قهوه 20 غرام", "coffee.ratio"), ("عجينه 500 غرام طحين", "dough.hydration"),
                           ("مقاس خاتم 55 ملم", "ring.size")):
            self.assertEqual(quick_answers.route(text)[0], tool, text)


if __name__ == "__main__":
    unittest.main()
