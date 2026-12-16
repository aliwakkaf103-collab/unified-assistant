from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCREENS = ROOT / "apps/web/src/screens/CoreScreens.tsx"
GOVERNANCE = ROOT / "apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx"


class TestDashboardRiskLevelI18n(unittest.TestCase):
    def test_dashboard_approvals_card_reuses_shared_risk_keys(self) -> None:
        screens = SCREENS.read_text(encoding="utf-8")
        card = screens[screens.index("function PendingApprovalsCard"):screens.index("function RecentActivityCard")]
        # The dashboard reuses B2's RISK_KEYS map (single source, no duplicated keys)
        # and falls back to the raw value for unknown levels.
        self.assertIn("RISK_KEYS[String(a.risk_level)]", card)
        self.assertNotIn('{String(a.risk_level)}</Badge>', card)
        self.assertIn('import { RISK_KEYS } from "./riskKeys";', screens)

    def test_risk_keys_map_is_exported_from_governance_screen(self) -> None:
        governance = GOVERNANCE.read_text(encoding="utf-8")
        # RISK_KEYS now lives in screens/riskKeys.ts (so CoreScreens does not pull the governance
        # screen into the first bundle) and is re-exported from the governance screen.
        self.assertIn("export { RISK_KEYS }", governance)
        governance = (GOVERNANCE.parent / "riskKeys.ts").read_text(encoding="utf-8")
        self.assertIn("export const RISK_KEYS", governance)
        self.assertIn('low: "riskLow"', governance)
        self.assertIn('medium: "riskMedium"', governance)
        self.assertIn('high: "riskHigh"', governance)


if __name__ == "__main__":
    unittest.main()
