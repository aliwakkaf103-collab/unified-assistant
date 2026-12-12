from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_tools_card_has_empty_state():
    """The tools card rendered a blank grid when no tools were registered."""
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert '{t("emptyTools")}' in s
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("emptyTools:") == 2
