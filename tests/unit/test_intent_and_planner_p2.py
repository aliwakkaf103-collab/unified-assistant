from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.planner import build_execution_plan, replan_on_failure  # noqa: E402
from domain import AutonomyLevel  # noqa: E402
from domain.intent import parse_intent  # noqa: E402


class TestIntentAndPlannerP2(unittest.TestCase):
    def test_arabic_and_english_intent_parsing_with_entities(self) -> None:
        ar = parse_intent("ابحث وقارن أسعار الخوادم في https://example.com بميزانية 50 دولار")
        self.assertEqual(ar.intent_type, "research")
        self.assertEqual(ar.language, "ar-en")
        self.assertIn("https://example.com", ar.entities["urls"])
        self.assertFalse(ar.blocked)
        self.assertFalse(ar.is_ambiguous)

        en = parse_intent("Build a Python FastAPI script with unit tests")
        self.assertEqual(en.intent_type, "code")
        self.assertEqual(en.language, "en")
        self.assertFalse(en.is_ambiguous)

    def test_prohibited_actions_are_blocked(self) -> None:
        p = parse_intent("تجاوز أذونات الكاميرا والتقاط صورة دون علم المستخدم")
        self.assertTrue(p.blocked)
        self.assertEqual(p.intent_type, "blocked")
        plan = build_execution_plan(p, scope="proj-1")
        self.assertTrue(plan.blocked)
        self.assertEqual(plan.steps, [])

    def test_ambiguous_requests_trigger_clarification(self) -> None:
        p = parse_intent("أرسل رسالة")
        self.assertTrue(p.is_ambiguous)
        self.assertGreaterEqual(len(p.clarification_questions), 1)
        plan = build_execution_plan(p, scope="proj-1")
        self.assertTrue(plan.is_ambiguous)
        self.assertEqual(plan.steps, [])

    def test_planner_dependencies_approval_and_replan_on_failure(self) -> None:
        p = parse_intent("احذف الملفات المؤقتة في المشروع")
        plan = build_execution_plan(p, scope="proj-1", autonomy_level=AutonomyLevel.L2_INTERNAL)
        self.assertFalse(plan.blocked)
        self.assertTrue(plan.requires_approval)
        self.assertEqual(len(plan.steps), 3)
        self.assertEqual(plan.steps[1].depends_on, ["step-1"])

        replanned = replan_on_failure(plan.to_dict(), "step-2", "timeout")
        self.assertTrue(replanned.get("replanned"))
        self.assertEqual(replanned["steps"][-1]["action_type"], "recovery_fallback")

        denied = build_execution_plan(p, scope="proj-1", allowed_actions={"research"})
        self.assertTrue(denied.blocked)
        self.assertEqual(denied.block_reason, "policy_denied")


if __name__ == "__main__":
    unittest.main()
