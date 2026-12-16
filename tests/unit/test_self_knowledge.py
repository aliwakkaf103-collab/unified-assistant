"""Program batch 10: self-knowledge - deterministic AR+EN answers about A30 itself.
The dynamic facts are recomputed from the real registries here, so a claim that stops
being true (tool count changes shape, phone commands change, a fact loses its route)
fails this file."""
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

from app import quick_answers as qa  # noqa: E402
from app import self_knowledge as sk  # noqa: E402


class TestFactsComplete(unittest.TestCase):
    def test_28_facts(self):
        self.assertEqual(len(sk.FACT_IDS), 30)  # 25 through batch 10, +3 in b18, +2 in b22 (home/kitchen tools)

    def test_every_fact_has_both_languages(self):
        for fid in sk.FACT_IDS:
            en, ar = sk.fact_text(fid, ar=False), sk.fact_text(fid, ar=True)
            self.assertTrue(en.strip(), fid)
            self.assertTrue(ar.strip(), fid)
            self.assertNotEqual(en, ar, fid)
            self.assertTrue(re.search(r"[؀-ۿ]", ar), fid)  # the AR line is actually Arabic

    def test_unknown_fact_raises(self):
        self.assertRaises(ValueError, sk.fact_text, "nope")

    def test_ar_answers_use_western_digits(self):
        for fid in sk.FACT_IDS:
            self.assertFalse(re.search(r"[٠-٩]", sk.fact_text(fid, ar=True)), fid)


class TestDriftProof(unittest.TestCase):
    def test_tool_count_matches_registry(self):
        from app import answer_tools
        n = len(answer_tools.TOOLS)
        self.assertIn(str(n), sk.fact_text("tool_count", ar=False))
        self.assertIn(str(n), sk.fact_text("capabilities", ar=False))

    def test_phone_commands_match_allowlist(self):
        from app.device_command_policy import COMMAND_ALLOWLIST
        kinds = sorted(k for k, v in COMMAND_ALLOWLIST.items() if v.get("implemented") == "yes")
        out = sk.fact_text("phone", ar=False)
        self.assertIn(str(len(kinds)), out)
        for k in kinds:
            self.assertIn(k.replace("device.", ""), out)

    def test_no_infra_specifics(self):
        banned = ("neon", "railway", "render", "cloudflare", "postgres", "sqlite", "supabase", "aws", "gcp")
        for fid in ("storage", "cost"):
            for lang in (False, True):
                low = sk.fact_text(fid, ar=lang).lower()
                for b in banned:
                    self.assertNotIn(b, low, f"{fid}/{lang}")


_PHRASINGS = {
    "health_tools": ["what health tools do you have", "شو ادوات الصحه عندك"],
    "money_tools": ["what money tools can you do", "شو ادوات المصاري عندك"],
    "fun_tools": ["can you tell my zodiac", "بتعرف شو برجي"],
    "capabilities": ["what can you do", "شو بتقدر تعمل"],
    "hard_limits": ["what can't you do", "شو ما بتقدر تعمل"],
    "identity": ["who are you", "مين انت"],
    "owner": ["who do you work for", "مين صاحبك"],
    "memory": ["do you remember me", "شو بتذكر عني"],
    "storage": ["where is my data stored", "وين بياناتي"],
    "who_sees": ["who can see my data", "مين بيشوف بياناتي"],
    "send_messages": ["can you send messages for me", "بتقدر تبعت رسائل عني"],
    "money": ["can you buy things", "بتقدر تشتري"],
    "browse": ["can you browse the internet", "بتقدر تتصفح النت"],
    "phone": ["can you control my phone", "بتقدر تتحكم بتليفوني"],
    "tool_count": ["how many tools do you have", "كم اداة عندك"],
    "cost": ["how much do you cost", "قديش بتكلف"],
    "always_right": ["are you always right", "بتغلط"],
    "sources": ["how do you know the weather", "من وين بتجيب الطقس"],
    "languages": ["what languages do you speak", "شو لغاتك"],
    "screen": ["can you see my screen", "بتشوف شاشتي"],
    "model": ["are you chatgpt", "انت شات جي بي تي"],
    "approvals": ["why do you ask for approval", "ليش بتطلب موافقه"],
    "delete": ["what happens when i delete something", "شو بيصير لما احذف شي"],
    "delete_data": ["how do i delete my data", "كيف احذف بياناتي"],
    "other_people": ["can other people use you", "في غيري يستخدمك"],
    "emergency_stop": ["what is the emergency stop", "شو الايقاف الطارئ"],
    "teach": ["how do i teach you", "كيف علمك"],
    "where_tasks": ["where are my tasks", "وين مهامي"],
    "home_tools": ["what home tools do you have", "شو ادوات البيت عندك"],
    "kitchen_tools": ["what kitchen tools do you have", "شو ادوات المطبخ عندك"],
}


class TestRoutes(unittest.TestCase):
    def test_every_fact_routes_in_both_languages(self):
        for fid, phrases in _PHRASINGS.items():
            for p in phrases:
                r = qa.route(p)
                self.assertIsNotNone(r, p)
                self.assertEqual(r[0], "self.fact", p)
                self.assertEqual(r[1]["fact"], fid, p)

    def test_all_28_facts_have_phrasings(self):
        self.assertEqual(set(_PHRASINGS), set(sk.FACT_IDS))

    def test_answer_text_language_matches_question(self):
        self.assertIn("A30", qa.answer("who are you"))
        self.assertIn("A30", qa.answer("مين انت"))
        self.assertNotRegex(qa.answer("مين انت") or "", r"[٠-٩]")

    def test_emergency_stop_not_wiki(self):
        # regression: "what is the emergency stop" used to wiki-misroute
        r = qa.route("what is the emergency stop")
        self.assertEqual(r[0], "self.fact")

    def test_neighbors_untouched(self):
        self.assertEqual(qa.route("15% of 200")[0], "percent.calc")
        self.assertEqual(qa.route("what day is today")[0], "date.weekday")
        self.assertEqual(qa.route("who is messi")[0], "wiki.summary")
        self.assertIsNone(qa.route("can you send me the weather"))


if __name__ == "__main__":
    unittest.main()
