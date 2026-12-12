"""SOC incident correlation must not submit an empty title.

An empty title fired a correlation API call that could only fail or create a
meaningless incident; the field is now natively required.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "screens" / "SocSecurityScreen.tsx"


def test_incident_title_input_is_required():
    src = SRC.read_text(encoding="utf-8")
    i = src.find('t("socIncidentTitleLabel")} value={incidentTitle}')
    assert i != -1
    tag_start = src.rfind("<input", 0, i)
    assert "required" in src[tag_start:i]
