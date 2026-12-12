"""M10 slice 1: every technique classify_event_mitre can return has a playbook."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.soc_playbooks import PLAYBOOKS  # noqa: E402
from worker.soc_agent import classify_event_mitre  # noqa: E402


class PlaybookCoverage(unittest.TestCase):
    def test_every_classified_technique_has_a_playbook(self):
        samples = [("auth_fail", ""), ("role_change", ""), ("exfil", ""), ("token_reuse", ""), ("ping", "")]
        by_tech = {p["technique"]: p for p in PLAYBOOKS}
        for ev, summ in samples:
            _sev, _tactic, tech = classify_event_mitre(ev, summ)
            self.assertIn(tech, by_tech, tech)
            self.assertEqual(by_tech[tech]["severity"], classify_event_mitre(ev, summ)[0])

    def test_each_playbook_has_all_sections_and_ids_are_unique(self):
        self.assertEqual(len({p["id"] for p in PLAYBOOKS}), len(PLAYBOOKS))
        for p in PLAYBOOKS:
            for k in ("triage", "contain", "recover", "evidence"):
                self.assertTrue(p[k], f"{p['id']} {k}")

    def test_containment_always_needs_approval_wording_when_it_acts(self):
        for p in PLAYBOOKS:
            acting = [c for c in p["contain"] if c.startswith("Propose")]
            for c in acting:
                self.assertIn("needs approval", c)


if __name__ == "__main__":
    unittest.main()
