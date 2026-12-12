from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_device_enroll_inputs_have_accessible_names():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert 'aria-label={t("deviceName")}' in s
    assert 'aria-label={t("deviceModel")}' in s
