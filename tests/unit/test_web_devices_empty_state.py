from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_devices_card_has_empty_state():
    """The enrolled-devices card rendered nothing when no devices existed."""
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert '{t("emptyDevices")}' in s
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("emptyDevices:") == 2
