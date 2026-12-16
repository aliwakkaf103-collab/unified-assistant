from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_knowledge_search_and_memory_category_labelled():
    s = ((SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text() + (SRC / "screens/KnowledgeScreen.tsx").read_text())
    assert 'aria-label={t("search")} value={query}' in s
    assert 'aria-label={t("memoryCategoryLabel")}' in s
