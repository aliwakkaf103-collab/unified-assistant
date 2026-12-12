import sys
import unittest
from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import app.answer_tools  # noqa: E402,F401  (registers every tool family)
from app import answer_tools, brain, brain_catalog, chat_actions, self_knowledge  # noqa: E402

TODAY = date(2026, 12, 9)  # a Wednesday


class Batch18Dates(unittest.TestCase):
    """Items 389-393: relative dates, weekday names, Arabic day words."""

    def test_relative_en(self):
        self.assertEqual(brain.parse_date("in 3 days", today=TODAY), date(2026, 12, 12))
        self.assertEqual(brain.parse_date("in 2 weeks", today=TODAY), date(2026, 12, 23))

    def test_relative_ar(self):
        self.assertEqual(brain.parse_date("بعد 3 ايام", today=TODAY), date(2026, 12, 12))
        self.assertEqual(brain.parse_date("بعد اسبوعين", today=TODAY), date(2026, 12, 23))
        self.assertEqual(brain.parse_date("بعد يومين", today=TODAY), date(2026, 12, 11))

    def test_arabic_digit_relative(self):
        self.assertEqual(brain.parse_date("بعد ٣ ايام", today=TODAY), date(2026, 12, 12))

    def test_weekday_en(self):
        self.assertEqual(brain.parse_date("next friday", today=TODAY), date(2026, 12, 11))
        self.assertEqual(brain.parse_date("friday", today=TODAY), date(2026, 12, 11))
        self.assertEqual(brain.parse_date("wednesday", today=TODAY), date(2026, 12, 16))  # strictly future

    def test_weekday_ar(self):
        self.assertEqual(brain.parse_date("الجمعة الجاي", today=TODAY), date(2026, 12, 11))
        self.assertEqual(brain.parse_date("يوم السبت", today=TODAY), date(2026, 12, 12))
        self.assertEqual(brain.parse_date("الجمعه", today=TODAY), date(2026, 12, 11))

    def test_new_day_words(self):
        self.assertEqual(brain.parse_date("بعد بكرا", today=TODAY), date(2026, 12, 11))
        self.assertEqual(brain.parse_date("اول مبارح", today=TODAY), date(2026, 12, 7))

    def test_old_forms_still_work(self):
        self.assertEqual(brain.parse_date("2027-01-31", today=TODAY), date(2027, 1, 31))
        self.assertEqual(brain.parse_date("31/01/2027", today=TODAY), date(2027, 1, 31))
        self.assertEqual(brain.parse_date("tomorrow", today=TODAY), date(2026, 12, 10))
        with self.assertRaises(ValueError):
            brain.parse_date("some random words", today=TODAY)


class Batch18Places(unittest.TestCase):
    """Item 394: Syrian cities resolve."""

    def test_syrian_cities(self):
        for name in ("aleppo", "homs", "latakia", "حلب", "حمص", "اللاذقيه", "اللاذقية", "حماة", "حماه"):
            self.assertEqual(brain.resolve_tz(name), "Asia/Damascus", name)


class Batch18ToolLayer(unittest.TestCase):
    """Item 395: the new words work through the tool layer."""

    def test_date_diff_accepts_relative(self):
        out = chat_actions._local_tool("date.diff", {"from": "today", "to": "in 3 days"})
        self.assertIn("3 days", out)

    def test_date_diff_accepts_arabic_weekday(self):
        from datetime import datetime
        from unittest import mock
        from zoneinfo import ZoneInfo

        # Fixed clock: a weekday name is the next occurrence, strictly future,
        # so on a Friday "الجمعة الجاي" is the following Friday (+7).
        fri = date(2026, 12, 11)  # a Friday
        self.assertEqual(brain.parse_date("الجمعة الجاي", today=fri), date(2026, 12, 18))
        sat = date(2026, 12, 12)
        self.assertEqual(brain.parse_date("الجمعة الجاي", today=sat), date(2026, 12, 18))
        # Tool layer with brain's own datetime clock frozen (no midnight race),
        # real Arabic parsing, exact output.
        tz = ZoneInfo("Asia/Damascus")
        cases = (
            (datetime(2026, 12, 11, 12, 0, tzinfo=tz), "7 days from 2026-12-11 to 2026-12-18"),
            (datetime(2026, 12, 12, 12, 0, tzinfo=tz), "6 days from 2026-12-12 to 2026-12-18"),
        )
        for frozen, want in cases:
            with mock.patch.object(brain, "datetime") as dt:
                dt.now.return_value = frozen
                out = chat_actions._local_tool("date.diff", {"from": "today", "to": "الجمعة الجاي"})
            self.assertEqual(out, want, frozen.isoformat())

    def test_tz_convert_accepts_syrian_city(self):
        out = answer_tools.TOOLS["tz.convert"][1]({"time": "2026-12-09 12:00", "from": "دمشق", "to": "حلب"})
        self.assertIn("12:00", out)


class Batch18Teaching(unittest.TestCase):
    """Items 396-400: EXAMPLES and GUIDE knowledge."""

    def test_examples_cover_fx(self):
        self.assertIn('"tool":"fx.rate"', brain.EXAMPLES)

    def test_examples_cover_arabic_api_chain(self):
        self.assertIn('"op":"tasks.list"', brain.EXAMPLES)
        self.assertIn("تصليح السيارة", brain.EXAMPLES)

    def test_examples_cover_relative_date(self):
        self.assertIn("in 3 weeks", brain.EXAMPLES)

    def test_examples_still_parse(self):
        # b14's test_examples_json_parses_and_names_real_tools owns the parse+real-tools pin for
        # every blob in EXAMPLES; here we only assert the new blobs join that pinned set.
        from test_brain_batch14 import _example_jsons
        import json
        blobs = _example_jsons()
        parsed = [json.loads(b) for b in blobs]
        tools = {c["tool"] for d in parsed for c in (d.get("calls") or [])}
        self.assertIn("fx.rate", tools)

    def test_guide_mentions_everyday_tools(self):
        for word in ("zodiac", "tips", "water intake", "protein", "caffeine"):
            self.assertIn(word, brain.GUIDE)

    def test_guide_constants_drift_guard(self):
        self.assertIn(f"Maximum {brain.MAX_CALLS} calls", brain.GUIDE)
        for mode in ("chat", "action", "ask", "phone"):
            self.assertEqual(brain.normalize_mode({"mode": mode}), mode)


class Batch18Normalizers(unittest.TestCase):
    """Items 401-405: argument aliases, tool aliases, fill_missing_query, explain_invalid cap, fuzzy canonical."""

    def test_answer_tool_arg_aliases(self):
        out = brain.normalize_live_args("water.intake", {"weight": "70"})
        self.assertEqual(out["weight_kg"], "70")
        out = brain.normalize_live_args("bmi.calc", {"weight": "70", "height": "180"})
        self.assertEqual((out["kg"], out["cm"]), ("70", "180"))
        out = brain.normalize_live_args("tip.calc", {"amount": "250"})
        self.assertEqual(out["bill"], "250")
        out = brain.normalize_live_args("budget.split", {"salary": "3000"})
        self.assertEqual(out["income"], "3000")

    def test_bare_tool_aliases_land(self):
        for bare, real in (("bmi", "bmi.calc"), ("zakat", "zakat.calc"), ("vat", "vat.calc"), ("gpa", "gpa.calc"),
                           ("loan", "loan.payment"), ("steps", "steps.convert"), ("water", "water.intake"),
                           ("tip", "tip.calc"), ("zodiac", "zodiac.sign"), ("dice", "dice.roll"),
                           ("caffeine", "caffeine.limit"), ("protein", "protein.goal")):
            self.assertEqual(brain.TOOL_ALIASES[bare], real)
            self.assertIn(real, chat_actions.TOOLS)

    def test_fill_missing_query_shared(self):
        calls = brain.fill_missing_query([{"tool": "web.search", "args": {}}, {"tool": "task.list", "args": {}}], "شو أخبار سوريا")
        self.assertEqual(calls[0]["args"]["query"], "شو أخبار سوريا")
        self.assertEqual(calls[1]["args"], {})
        calls = brain.fill_missing_query([{"tool": "web.search", "args": {"query": "x"}}], "y")
        self.assertEqual(calls[0]["args"]["query"], "x")

    def test_explain_invalid_capped(self):
        calls = [{"tool": f"zzz.fake{i}", "args": {}} for i in range(6)]
        line = brain.explain_invalid(calls, chat_actions.TOOLS, chat_actions.API_OPS)
        self.assertIn("and 3 more", line)
        self.assertNotIn("zzz.fake5", line)

    def test_fuzzy_canonical_accept(self):
        self.assertEqual(brain.canonical_name("task.lst", {"task.list": 1, "task.get": 1}, {}), "task.list")
        self.assertEqual(brain.canonical_name("Task_List", {"task.list": 1}, {}), "task.list")  # classic path still first

    def test_fuzzy_canonical_reject_ambiguous(self):
        name = brain.canonical_name("task.lists", {"task.list": 1}, {"tasks.list": 1})
        self.assertEqual(name, "task.lists")  # two close matches -> untouched for explain_invalid

    def test_fuzzy_canonical_reject_distant(self):
        self.assertEqual(brain.canonical_name("completely.unknown", {"task.list": 1}, {}), "completely.unknown")


class Batch18Catalog(unittest.TestCase):
    """Items 406-409: prompt size, two-way family coverage, slim arg hints, /tools purposes."""

    def test_composed_prompt_size(self):
        from app import phone_nl
        composed = len(phone_nl._SYSTEM + brain.now_line())
        # 18408 measured on this branch with 137 tools; the prompt budget is 20000.
        self.assertLess(composed, 20000)

    def test_no_dead_families(self):
        live = {brain_catalog.family_of(t) for t in chat_actions.TOOLS if t != "api"}
        live |= {op.split(".")[0] for op in chat_actions.API_OPS}
        live.add("api")
        dead = set(brain_catalog.FAMILY_PURPOSE) - live
        self.assertEqual(dead, set(), f"dead families: {dead}")

    def test_slim_entries_carry_arg_names(self):
        from app.chat_actions import TOOLS_PROMPT
        # batch 25: family lines carry the prefix once, before the colon.
        for entry in ("water: intake(weight_kg)", "tip: calc(bill", "protein: goal(weight_kg"):
            self.assertIn(entry, TOOLS_PROMPT)

    def test_tools_answer_has_purposes(self):
        text = brain.capabilities_text(chat_actions.TOOLS, chat_actions.API_OPS)
        self.assertIn("Tool families:", text)
        self.assertIn("math (", text)
        self.assertIn(" - exact arithmetic", text)


class Batch18ExecutionTruth(unittest.TestCase):
    """Items 410-413: AR failure outcomes, self-knowledge facts, plan log fields."""

    def test_outcome_arabic_failures(self):
        self.assertEqual(brain.outcome_of(["web.search: ما قدرت أوصل للمصدر هلق"]), "failed")
        self.assertEqual(brain.outcome_of(["fx.rate: فشل الاتصال"]), "failed")
        self.assertEqual(brain.outcome_of(["task.list: 3 tasks"]), "success")

    def test_self_knowledge_new_facts(self):
        for q, fid in (("what health tools do you have", "health_tools"),
                       ("شو ادوات الصحه عندك", "health_tools"),
                       ("what money tools can you do", "money_tools"),
                       ("شو ادوات المصاري عندك", "money_tools"),
                       ("can you tell my zodiac", "fun_tools"),
                       ("بتعرف شو برجي", "fun_tools")):
            self.assertEqual(self_knowledge.match(q), fid, q)
        for fid in ("health_tools", "money_tools", "fun_tools"):
            self.assertTrue(self_knowledge.fact_text(fid, ar=False).strip())
            self.assertTrue(self_knowledge.fact_text(fid, ar=True).strip())

    def test_plan_log_fields(self):
        fields = brain.plan_log_fields("action", [{"tool": "task.list"}, {"tool": "x.y"}], 2, {"task.list": 1})
        self.assertEqual(fields, {"n": 2, "dropped": 2, "unknown": "x.y"})
        fields = brain.plan_log_fields("action", [{"tool": "task.list"}], 0, {"task.list": 1})
        self.assertEqual(fields["unknown"], "")


if __name__ == "__main__":
    unittest.main()
