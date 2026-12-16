"""RTL/bidi guards: dynamic text isolates its own direction, no physical left/right styling."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"
KNOW = (WEB / "screens" / "KnowledgeAndGovernanceScreens.tsx").read_text(encoding="utf-8")
CORE = (WEB / "screens" / "CoreScreens.tsx").read_text(encoding="utf-8")
SOC = (WEB / "screens" / "SocSecurityScreen.tsx").read_text(encoding="utf-8")
CSS = (WEB / "styles" / "global.css").read_text(encoding="utf-8")

TEXT_TAG = re.compile(r"<(strong|p|td)((?: [a-zA-Z-]+=(?:\"[^\"]*\"|\{\{[^}]*\}\}|\{[^}]*\}))*)>\{String\(")


class TestBidi(unittest.TestCase):
    def test_notification_title_and_body_are_separate_auto_direction_paragraphs(self) -> None:
        self.assertIn('<p className="notif-title" dir="auto">', KNOW)
        self.assertIn('<p className="notif-body" dir="auto">', KNOW)
        self.assertNotIn("<strong>{String(n.title)}</strong> —", KNOW)  # the old single-line "title — body" mix
        self.assertRegex(CSS, r"\.notif-body\s*\{[^}]*unicode-bidi:\s*plaintext")

    def test_dynamic_text_tags_carry_dir_auto(self) -> None:
        offenders = []
        for name, src in (("core", CORE), ("knowledge", KNOW), ("soc", SOC)):
            for m in TEXT_TAG.finditer(src):
                if "dir=" not in m.group(2) and 'data-label="Action"' not in m.group(2):
                    line = src.count("\n", 0, m.start()) + 1
                    offenders.append(f"{name}:{line}")
        self.assertEqual(offenders, [], "dynamic text without dir=auto: " + ", ".join(offenders))

    def test_numeric_usage_cells_are_ltr_isolated(self) -> None:
        # Labels are localized (usage-i18n); the assertion targets the numeric cell shape.
        for key in ("usageColModel", "usageColTokens", "usageColCost"):
            self.assertRegex(KNOW, rf'data-label=\{{t\("{key}"\)\}}><bdi dir="ltr">')

    def test_no_physical_left_right_in_css_or_inline_styles(self) -> None:
        css_no_rtl = re.sub(r'\[dir="rtl"\][^{]*\{[^}]*\}', "", CSS)
        self.assertNotRegex(css_no_rtl, r"(?<![-\w])(margin|padding)-(left|right)\s*:")
        self.assertNotRegex(css_no_rtl, r"text-align:\s*(left|right)")
        for src in (CORE, KNOW, SOC):
            self.assertNotRegex(src, r"(marginLeft|marginRight|paddingLeft|paddingRight|textAlign:\s*\"(left|right)\")")

    def test_gmail_notifications_have_both_language_keys(self) -> None:
        tr = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
        for key in ("notifGmailExpiringTitle", "notifGmailExpiringBody", "notifGmailReauthTitle", "notifGmailReauthBody"):
            self.assertEqual(tr.count(f"{key}:"), 2, key)


if __name__ == "__main__":
    unittest.main()
