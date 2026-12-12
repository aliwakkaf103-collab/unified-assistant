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
ADR = (ROOT_DIR / "docs" / "adr" / "0002-three-tier-role-model.md").read_text(encoding="utf-8")


class TestAdr(unittest.TestCase):
    def test_status_is_approved_by_owner(self):
        self.assertIn("معتمد (Approved)", ADR)
        self.assertIn("2026-12-06", ADR)

    def test_names_all_three_tiers_and_open_questions(self):
        for tier in ("Super admin", "Subscriber", "Chat user", "أسئلة مفتوحة"):
            self.assertIn(tier, ADR)

    def test_references_real_domain_roles(self):
        import sys as _s
        from domain import Role  # noqa: E402

        for role in Role:
            self.assertIn(role.value, ADR)


if __name__ == "__main__":
    unittest.main()
