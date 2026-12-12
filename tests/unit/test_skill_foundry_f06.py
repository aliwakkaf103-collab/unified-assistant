from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)
from worker.skill_foundry import draft_skill, slugify  # noqa: E402
from worker.skill_sandbox import validate_skill_manifest  # noqa: E402


class TestFoundry(unittest.TestCase):
    def test_draft_is_valid_and_safe(self):
        d = draft_skill("Weekly Summary!", "Summarise my week", wanted_tools=["calculator"])
        self.assertEqual(d["approval_status"], "draft")
        self.assertEqual(d["validation_errors"], [])
        self.assertEqual(d["manifest"]["skill_id"], "weekly-summary")
        self.assertEqual(d["manifest"]["allowed_tools"], ["calculator"])
        self.assertTrue(d["needs_human_review"])
        self.assertEqual(validate_skill_manifest(d["manifest"]), [])

    def test_dangerous_tools_dropped(self):
        d = draft_skill("x", "y", wanted_tools=["external_notify", "shell", "knowledge_search"])
        self.assertEqual(d["manifest"]["allowed_tools"], ["knowledge_search"])
        self.assertEqual(d["dropped_tools"], ["external_notify", "shell"])
        self.assertEqual(d["manifest"]["permissions"], [])

    def test_slug_and_defaults(self):
        self.assertEqual(slugify("  !!  "), "skill")
        self.assertEqual(draft_skill("", "")["manifest"]["allowed_tools"], ["knowledge_search"])


if __name__ == "__main__":
    unittest.main()
