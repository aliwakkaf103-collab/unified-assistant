from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_device_form_resets_model_and_is_labelled():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert 'setDeviceName("");\n                setDeviceModel("");' in s
    assert 'aria-label={t("deviceName")}' in s and 'aria-label={t("deviceModel")}' in s
