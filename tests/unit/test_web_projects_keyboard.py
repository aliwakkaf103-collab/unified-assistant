from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCREENS = ROOT / "apps/web/src/screens/CoreScreens.tsx"


class TestProjectsEditKeyboard(unittest.TestCase):
    def test_escape_cancels_the_edit_form_without_saving(self) -> None:
        screens = SCREENS.read_text(encoding="utf-8")
        projects = screens[screens.index("export function ProjectsScreen"):screens.index("function PlatformHealthCard")]
        edit_form = projects[projects.index("editingId === id &&"):]
        self.assertIn('isEscapeDismiss(e)', edit_form)  # b6/ime-escape: IME-safe helper
        self.assertIn('setEditingId("")', edit_form)
        # The handler prevents the default so no outer handler can also fire.
        self.assertIn("e.preventDefault()", edit_form)


if __name__ == "__main__":
    unittest.main()
