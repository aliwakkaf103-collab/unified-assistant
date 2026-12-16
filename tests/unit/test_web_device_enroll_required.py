"""Device enroll: the device-name field must be natively required.

The submit handler silently returned on an empty name (no feedback at all);
marking the input required gives native validation and error announcement.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "screens" / "KnowledgeAndGovernanceScreens.tsx"


def test_device_name_input_is_required():
    src = SRC.read_text(encoding="utf-8")
    i = src.find('t("deviceName")} value={deviceName}')
    assert i != -1
    tag_start = src.rfind("<input", 0, i)
    assert "required" in src[tag_start:i]
