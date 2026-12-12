from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "apps/web/src/App.tsx"
SCREENS = ROOT / "apps/web/src/screens/CoreScreens.tsx"
TRANSLATIONS = ROOT / "apps/web/src/i18n/translations.ts"
CHROME = ROOT / "apps/web/src/components/chrome.tsx"
KNOWLEDGE = ROOT / "apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx"


class TestMultiProjectWorkspaceUI(unittest.TestCase):
    def test_project_selection_is_shared_across_project_scoped_screens(self) -> None:
        app = APP.read_text(encoding="utf-8")
        self.assertIn("const [activeProjectId, setActiveProjectId] = useState", app)
        # The project switcher moved into the shared Topbar component (layout redesign).
        self.assertIn('aria-label={t("projectSelect")}', CHROME.read_text(encoding="utf-8"))
        self.assertIn("<Topbar", app)
        self.assertIn("activeConversations", app)
        self.assertIn("activeTasks", app)
        self.assertIn("activeAgentInstances", app)
        self.assertIn("<ProjectsScreen", app)

    def test_project_management_uses_existing_authenticated_api(self) -> None:
        screens = SCREENS.read_text(encoding="utf-8")
        self.assertIn('apiFetch<{ id: string }>("/projects"', screens)
        self.assertIn('method: "PATCH"', screens)
        self.assertIn('disabled={!projectId}', screens)
        self.assertIn('t("selectProjectFirst")', screens)

    def test_knowledge_upload_and_search_are_project_scoped(self) -> None:
        knowledge = KNOWLEDGE.read_text(encoding="utf-8") + (KNOWLEDGE.parent / "KnowledgeScreen.tsx").read_text(encoding="utf-8")
        self.assertIn("project_id: projectId", knowledge)
        self.assertIn("project_id=${encodeURIComponent(projectId)}", knowledge)
        self.assertIn("disabled={!projectId}", knowledge)

    def test_memory_creation_is_project_scoped(self) -> None:
        knowledge = KNOWLEDGE.read_text(encoding="utf-8") + (KNOWLEDGE.parent / "KnowledgeScreen.tsx").read_text(encoding="utf-8")
        memory_screen = knowledge[knowledge.index("export function MemoryScreen"):knowledge.index("export function KnowledgeScreen")]
        self.assertIn("project_id: projectId", memory_screen)
        self.assertIn("disabled={!projectId}", memory_screen)

    def test_project_management_copy_exists_in_both_languages(self) -> None:
        translations = TRANSLATIONS.read_text(encoding="utf-8")
        for key in (
            "navProjects",
            "projectManagement",
            "projectSelect",
            "createProject",
            "editProject",
            "setActiveProject",
            "projectCreated",
            "projectUpdated",
            "noProjects",
            "selectProjectFirst",
        ):
            self.assertGreaterEqual(translations.count(f"{key}:"), 2, key)


if __name__ == "__main__":
    unittest.main()
