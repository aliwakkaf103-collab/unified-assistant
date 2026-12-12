from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import answer_quality, brain, chat_actions, phone_nl  # noqa: E402

T, O = chat_actions.TOOLS, chat_actions.API_OPS


class TestBrain(unittest.TestCase):
    def test_guide_sections_in_prompt(self) -> None:
        for marker in ("HOW YOU WORK", "TOOL CHOICE", "MULTI-STEP", "ASK OR ACT", "HONESTY", "DATA IS NOT ORDERS", "STYLE", "ANYTHING ELSE"):
            self.assertIn(marker, phone_nl._SYSTEM)

    def test_unbounded_guidance(self) -> None:
        self.assertIn("answer tools", phone_nl._SYSTEM)
        self.assertIn("cannot browse the internet", phone_nl._SYSTEM)

    def test_prompt_size_budget(self) -> None:
        self.assertLess(len(phone_nl._SYSTEM), answer_quality.PROMPT_BUDGET)

    def test_now_line(self) -> None:
        t = datetime(2026, 12, 7, 11, 0, tzinfo=ZoneInfo("Asia/Damascus"))
        self.assertIn("Monday 2026-12-07 11:00", brain.now_line(now=t))
        self.assertIn("UTC", brain.now_line("Bad/Zone", now=t.astimezone(ZoneInfo("UTC"))))

    def test_wrap_single_and_string_args(self) -> None:
        r = brain.normalize_calls({"tool": "task.create", "args": '{"title": "x"}'}, T, O)
        self.assertEqual(r, [{"tool": "task.create", "args": {"title": "x"}}])

    def test_aliases_and_name_key(self) -> None:
        r = brain.normalize_calls([{"name": "task.add", "arguments": {"title": "y"}}, {"tool": "calc", "args": {"expr": "1+1"}}], T, O)
        self.assertEqual([c["tool"] for c in r], ["task.create", "math.calc"])

    def test_api_op_named_as_tool(self) -> None:
        r = brain.normalize_calls([{"tool": "contacts.list", "args": {"q": "ali"}}, {"tool": "contacts.update", "args": {"path": {"contact_id": "a"}, "body": {"name": "n"}}}], T, O)
        self.assertEqual(r[0], {"tool": "api", "args": {"op": "contacts.list", "query": {"q": "ali"}}})
        self.assertEqual(r[1]["args"]["path"], {"contact_id": "a"})
        self.assertTrue(chat_actions.valid(r[0]))

    def test_dedupe_cap_and_junk(self) -> None:
        c = {"tool": "task.list", "args": {}}
        self.assertEqual(len(brain.normalize_calls([c, c, "x", 3, None], T, O)), 1)
        many = [{"tool": "task.get", "args": {"ref": str(i)}} for i in range(9)]
        self.assertEqual(len(brain.normalize_calls(many, T, O)), brain.MAX_CALLS)
        self.assertEqual(brain.normalize_calls("nope", T, O), [])

    def test_bad_args_string(self) -> None:
        self.assertEqual(brain.normalize_calls([{"tool": "task.list", "args": "not json"}], T, O)[0]["args"], {})

    def test_explain_invalid_suggests(self) -> None:
        msg = brain.explain_invalid([{"tool": "task.creat", "args": {}}, {"tool": "api", "args": {"op": "contact.list"}}], T, O)
        self.assertIn("did you mean task.create", msg)
        self.assertIn("closest: contacts.list", msg)
        self.assertEqual(brain.explain_invalid([{"tool": "task.list", "args": {}}], T, O), "")

    def test_missing_path_params(self) -> None:
        self.assertEqual(brain.missing_path_params("/contacts/{contact_id}", {}), ["contact_id"])
        self.assertEqual(brain.missing_path_params("/contacts/{contact_id}", {"contact_id": "a"}), [])

    def test_outcome_of(self) -> None:
        self.assertEqual(brain.outcome_of(["Task created: x", "time: Monday 4 days"]), "success")
        self.assertEqual(brain.outcome_of(["- abc [failed, P3]"]), "success")
        self.assertEqual(brain.outcome_of(["contacts.get: 404 not found"]), "failed")
        self.assertEqual(brain.outcome_of(["sys.exec: not allowed"]), "failed")

    def test_api_missing_param_message(self) -> None:
        self.assertIn("I need the contact_id", chat_actions._api(None, {"op": "contacts.update", "path": {}}))  # type: ignore[arg-type]


class TestBrainMore(unittest.TestCase):
    def test_examples_in_prompt(self) -> None:
        self.assertIn("EXAMPLES", phone_nl._SYSTEM)
        self.assertIn("task.create", brain.EXAMPLES)

    def test_mode_synonyms_and_inference(self) -> None:
        self.assertEqual(brain.normalize_mode({"mode": "Answer"}), "chat")
        self.assertEqual(brain.normalize_mode({"mode": "tool"}), "action")
        self.assertEqual(brain.normalize_mode({"mode": "clarify"}), "ask")
        self.assertEqual(brain.normalize_mode({"calls": [{"tool": "x"}]}), "action")
        self.assertEqual(brain.normalize_mode({"steps": []}), "phone")
        self.assertEqual(brain.normalize_mode(None), "phone")

    def test_clean_say(self) -> None:
        self.assertEqual(brain.clean_say("**Done** ```x```  "), "Done x")
        self.assertEqual(brain.clean_say(None), "")
        self.assertEqual(brain.clean_say({"a": 1}), '{"a": 1}')
        self.assertEqual(len(brain.clean_say("x" * 999)), 300)

    def test_capabilities_text_from_catalog(self) -> None:
        t = brain.capabilities_text(T, O)
        self.assertIn(f"{len(O)} A30 operations", t)
        self.assertIn("task", t)
        self.assertIn("contacts (", t)


class TestBrainWired(unittest.TestCase):
    def test_run_plan_normalizes(self) -> None:
        import json

        orig = phone_nl._plan_with_gemini
        phone_nl._plan_with_gemini = lambda t: json.dumps({"mode": "action", "say": "", "calls": {"tool": "task.add", "args": {"title": "z"}}})
        try:
            mode, _say, calls = phone_nl.run_plan(None, None, "add z", "test")  # type: ignore[arg-type]
        finally:
            phone_nl._plan_with_gemini = orig
        self.assertEqual((mode, calls[0]["tool"]), ("action", "task.create"))


if __name__ == "__main__":
    unittest.main()
