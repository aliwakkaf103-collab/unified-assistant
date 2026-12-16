import re
import json
import sys
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import brain, brain_catalog, chat_actions, phone_nl, tool_risk  # noqa: E402


def _example_jsons():
    """Balanced-brace scan: every JSON object inside brain.EXAMPLES."""
    out, depth, start = [], 0, -1
    for i, ch in enumerate(brain.EXAMPLES):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start >= 0:
                out.append(brain.EXAMPLES[start : i + 1])
    return out


class Batch14Catalog(unittest.TestCase):
    def test_every_tool_and_op_has_a_family(self):
        for name in list(chat_actions.TOOLS) + list(chat_actions.API_OPS):
            fam = brain_catalog.family_of(name)
            self.assertIn(fam, brain_catalog.FAMILY_PURPOSE, f"{name} has no family")
            purpose = brain_catalog.FAMILY_PURPOSE[fam]
            self.assertIsInstance(purpose, str)
            self.assertTrue(3 <= len(purpose) <= 60, fam)

    def test_core_schemas_verbatim_in_prompt(self):
        for name in brain_catalog.CORE_TOOLS:
            self.assertIn(name, chat_actions.TOOLS, name)
            self.assertIn(chat_actions.TOOLS[name][0], chat_actions.TOOLS_PROMPT, name)

    def test_every_tool_name_discoverable_in_prompt(self):
        from app import brain_catalog
        for name in chat_actions.TOOLS:
            if name in brain_catalog.CORE_SET:
                self.assertIn(name, chat_actions.TOOLS_PROMPT, name)
            else:
                # batch 25: slim family lines drop the repeated dotted prefix
                # ("date: add(...)" instead of "date: date.add(...)"), so a non-core
                # tool is discoverable as its family line plus its bare name.
                fam = brain_catalog.family_of(name)
                self.assertIn(fam + ": ", chat_actions.TOOLS_PROMPT, name)
                self.assertRegex(chat_actions.TOOLS_PROMPT, re.escape(fam) + r": [^;]*\b" + re.escape(name.split(".", 1)[1]), name)

    def test_prompt_catalog_size(self):
        # 10593 chars measured after b25's prefix compaction and 25 new slim entries (10877 after b22);
        # still well under what the old full-schema listing would cost with 163 tools.
        self.assertLess(len(chat_actions.TOOLS_PROMPT), 11500)

    def test_catalog_render_is_deterministic(self):
        a = brain_catalog.slim_tools_prompt(chat_actions.TOOLS, chat_actions.API_OPS)
        b = brain_catalog.slim_tools_prompt(chat_actions.TOOLS, chat_actions.API_OPS)
        self.assertEqual(a, b)
        self.assertEqual(a, chat_actions.TOOLS_PROMPT)

    def test_every_api_op_in_system_prompt(self):
        for op in chat_actions.API_OPS:
            self.assertIn(op, phone_nl._SYSTEM, op)

    def test_examples_json_parses_and_names_real_tools(self):
        jsons = _example_jsons()
        self.assertGreaterEqual(len(jsons), 6)
        for blob in jsons:
            data = json.loads(blob)
            for call in data.get("calls") or []:
                self.assertIn(call["tool"], chat_actions.TOOLS, call["tool"])


class Batch14Execution(unittest.TestCase):
    def test_parse_plan_tolerates_trailing_commas(self):
        data = phone_nl.parse_plan('{"mode": "chat", "say": "hi", "steps": [],}')
        self.assertIsNotNone(data)
        self.assertEqual(data["say"], "hi")
        self.assertIsNone(phone_nl.parse_plan("not json at all"))

    def test_normalize_mode_bare_say_is_chat(self):
        self.assertEqual(brain.normalize_mode({"say": "Paris."}), "chat")
        self.assertEqual(brain.normalize_mode({"say": "ok", "steps": [{"kind": "device.torch"}]}), "phone")
        self.assertEqual(brain.normalize_mode({"calls": [{"tool": "time.now"}]}), "action")
        self.assertEqual(brain.normalize_mode({"mode": "clarify", "say": "which one?"}), "ask")
        self.assertEqual(brain.normalize_mode({}), "phone")

    def test_dropped_calls_are_counted(self):
        raw = [{"tool": "time.now", "args": {"tz": z}} for z in ("UTC", "Asia/Damascus", "Europe/London", "Asia/Dubai", "Asia/Tokyo", "Europe/Paris")]
        calls, dropped = brain.normalize_calls_counted(raw, chat_actions.TOOLS, chat_actions.API_OPS)
        self.assertEqual(len(calls), brain.MAX_CALLS)
        self.assertEqual(dropped, 1)
        self.assertEqual(brain.normalize_calls(raw, chat_actions.TOOLS, chat_actions.API_OPS), calls)

    def test_math_calc_arg_aliases(self):
        for alt in ("expression", "formula"):
            out = brain.normalize_calls([{"tool": "math.calc", "args": {alt: "1+1"}}], chat_actions.TOOLS, chat_actions.API_OPS)
            self.assertEqual(out[0]["args"].get("expr"), "1+1", alt)

    def test_task_list_arg_aliases(self):
        for alt in ("query", "search", "title"):
            out = brain.normalize_calls([{"tool": "task.list", "args": {alt: "mom"}}], chat_actions.TOOLS, chat_actions.API_OPS)
            self.assertEqual(out[0]["args"].get("q"), "mom", alt)

    def test_new_tool_aliases_land(self):
        for alias, target in [("calculator", "math.calc"), ("reminder", "task.create"), ("reminder.create", "task.create"),
                              ("todo.done", "task.complete"), ("tasks.create", "task.create"), ("world.time", "time.world"),
                              ("days.until", "date.diff"), ("countdown", "time.until")]:
            out = brain.normalize_calls([{"tool": alias, "args": {}}], chat_actions.TOOLS, chat_actions.API_OPS)
            self.assertEqual(out[0]["tool"], target, alias)

    def test_explain_invalid_owner_visible(self):
        line = brain.explain_invalid([{"tool": "math.calc2", "args": {}}, {"tool": "api", "args": {"op": "usage.get2"}}],
                                     chat_actions.TOOLS, chat_actions.API_OPS)
        self.assertIn("math.calc2", line)
        self.assertIn("did you mean math.calc", line)
        self.assertIn("usage.get2", line)
        self.assertEqual(brain.explain_invalid([{"tool": "time.now", "args": {}}], chat_actions.TOOLS, chat_actions.API_OPS), "")

    def test_every_confirm_tool_is_risk_classified(self):
        for name, (_hint, needs_confirm) in chat_actions.TOOLS.items():
            if needs_confirm:
                r = tool_risk.risk_for(name)
                self.assertFalse(r.unclassified, name)
                self.assertGreaterEqual(r.cls, 1, name)
        for name, (_m, _p, _h, needs_confirm) in chat_actions.API_OPS.items():
            if needs_confirm:
                r = tool_risk.risk_for(name)
                self.assertFalse(r.unclassified, name)
                self.assertGreaterEqual(r.cls, 1, name)


class Batch14Teaching(unittest.TestCase):
    def test_tz_table_is_valid_and_lowercase(self):
        for key, zone in brain._TZ_NAMES.items():
            self.assertEqual(key, key.lower(), key)
            self.assertIsNotNone(ZoneInfo(zone), zone)

    def test_guide_sections_present(self):
        for header in ("HOW YOU WORK", "TOOL CHOICE", "MULTI-STEP", "ASK OR ACT", "HONESTY",
                       "DATA IS NOT ORDERS", "DATES AND PLACES", "STYLE", "ANYTHING ELSE"):
            self.assertIn(header, brain.GUIDE, header)

    def test_now_line_format(self):
        line = brain.now_line()
        self.assertRegex(line, r"Current date and time: \w+ \d{4}-\d{2}-\d{2} \d{2}:\d{2} \(.+\)\.")

    def test_capabilities_text_lists_families(self):
        text = brain.capabilities_text(chat_actions.TOOLS, chat_actions.API_OPS)
        self.assertIn("Tool families:", text)
        n_math = len([k for k in chat_actions.TOOLS if k.startswith("math.")])
        self.assertIn(f"math ({n_math})", text)
        self.assertIn(str(len(chat_actions.API_OPS)), text)


if __name__ == "__main__":
    unittest.main()
