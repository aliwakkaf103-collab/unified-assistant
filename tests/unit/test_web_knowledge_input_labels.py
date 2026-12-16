from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_knowledge_inputs_have_accessible_names():
    """The file picker had only a sibling <label> (no association) and the
    search box relied on its placeholder."""
    s = ((SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text() + (SRC / "screens/KnowledgeScreen.tsx").read_text())
    assert 'type="file" aria-label={t("uploadDocTitle")}' in s
    assert 'aria-label={t("search")} value={query}' in s
