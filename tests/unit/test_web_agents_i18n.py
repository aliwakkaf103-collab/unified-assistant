from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCREENS = ROOT / "apps/web/src/screens/CoreScreens.tsx"
TRANSLATIONS = ROOT / "apps/web/src/i18n/translations.ts"


def _ar_block(text: str) -> str:
    return text[text.index("  ar: {"):text.index("  en: {")]


def _en_block(text: str) -> str:
    return text[text.index("  en: {"):]


class TestAgentsScreenI18n(unittest.TestCase):
    def test_instances_card_title_is_translated(self) -> None:
        screens = SCREENS.read_text(encoding="utf-8")
        agents = screens[screens.index("export function AgentsScreen"):]
        self.assertNotIn("Running Instances", agents)
        self.assertIn('t("runningInstances")', agents)
        # The count is localized (Eastern digits in Arabic), not a raw number.
        self.assertIn('localizeDigits(instances.length, lang)', agents)

    def test_backend_enums_render_localized_with_fallback(self) -> None:
        screens = SCREENS.read_text(encoding="utf-8")
        self.assertIn("AGENT_COMPLEXITY_KEYS", screens)
        self.assertIn("AGENT_STATE_KEYS", screens)
        self.assertIn("agentEnumLabel(ag.default_complexity, AGENT_COMPLEXITY_KEYS, t)", screens)
        self.assertIn("agentEnumLabel(inst.state, AGENT_STATE_KEYS, t)", screens)
        # The raw max-cost prefix is translated instead of hardcoded English.
        self.assertIn('t("agentMaxCost").replace("{n}"', screens)
        self.assertNotIn("max ${String(ag.max_cost_usd)}", screens)

    def test_new_keys_exist_in_both_languages(self) -> None:
        translations = TRANSLATIONS.read_text(encoding="utf-8")
        ar = _ar_block(translations)
        en = _en_block(translations)
        for key in (
            "runningInstances",
            "agentMaxCost",
            "complexityLow",
            "complexityMedium",
            "complexityHigh",
            "stateWaiting",
            "stateDegraded",
            "stateStopping",
            "stateStopped",
        ):
            self.assertIn(f"{key}:", ar, f"{key} missing from ar")
            self.assertIn(f"{key}:", en, f"{key} missing from en")


if __name__ == "__main__":
    unittest.main()
