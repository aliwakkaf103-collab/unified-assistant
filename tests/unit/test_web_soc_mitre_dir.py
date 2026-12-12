"""The MITRE tactic/technique line is Latin-only text and must stay LTR in the Arabic UI.

Without dir="ltr" the RTL page scrambles the "MITRE: tactic / technique"
ordering (bidi algorithm treats the colon and slash as neutral).
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "screens" / "SocSecurityScreen.tsx"


def test_mitre_line_is_ltr():
    src = SRC.read_text(encoding="utf-8")
    i = src.find("MITRE:")
    assert i != -1
    div_open = src.rfind("<div", 0, i)
    assert 'dir="ltr"' in src[div_open:i]
