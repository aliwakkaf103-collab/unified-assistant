from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_agent_catalog_has_empty_state():
    """The catalog card rendered a blank grid when no agents were registered."""
    s = (SRC / "screens/CoreScreens.tsx").read_text()
    assert '{t("emptyAgentCatalog")}' in s
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("emptyAgentCatalog:") == 2
