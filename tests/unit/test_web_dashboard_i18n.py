from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCREENS = ROOT / "apps/web/src/screens/CoreScreens.tsx"
UI = ROOT / "apps/web/src/components/ui.tsx"


class TestDashboardNumeralsAndChartLabels(unittest.TestCase):
    def test_kpi_values_use_localized_digits(self) -> None:
        screens = SCREENS.read_text(encoding="utf-8")
        dashboard = screens[screens.index("export function DashboardScreen"):screens.index("const TASK_STATUS_KEYS")]
        self.assertIn("localizeDigits(projects.length, lang)", dashboard)
        self.assertIn("localizeDigits(agents.length, lang)", dashboard)
        self.assertIn("localizeDigits(tasks.length, lang)", dashboard)
        self.assertIn("localizeDigits(pendingCount, lang)", dashboard)
        self.assertNotIn('className="kpi-value">{projects.length}</strong>', dashboard)

    def test_chart_labels_translate_task_statuses(self) -> None:
        screens = SCREENS.read_text(encoding="utf-8")
        dashboard = screens[screens.index("export function DashboardScreen"):screens.index("const TASK_STATUS_KEYS")]
        # Known statuses go through TASK_STATUS_KEYS; unknown ones stay readable.
        self.assertIn("TASK_STATUS_KEYS[label]", dashboard)
        self.assertIn('formatValue={(n) => localizeDigits(n, lang)}', dashboard)

    def test_minibarchart_supports_value_formatting(self) -> None:
        ui = UI.read_text(encoding="utf-8")
        chart = ui[ui.index("export function MiniBarChart"):]
        self.assertIn("formatValue?: (value: number) => string", chart)
        self.assertIn("formatValue ? formatValue(item.value) : item.value", chart)

    def test_projects_counter_uses_localized_digits(self) -> None:
        screens = SCREENS.read_text(encoding="utf-8")
        projects = screens[screens.index("export function ProjectsScreen"):screens.index("function PlatformHealthCard")]
        self.assertIn("localizeDigits(activeProjects.length, lang)", projects)
        self.assertIn("localizeDigits(projects.length, lang)", projects)
        self.assertNotIn("{activeProjects.length} / {projects.length}", projects)


if __name__ == "__main__":
    unittest.main()
