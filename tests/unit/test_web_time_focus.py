"""Track (ax): bubble timestamp button shows its affordance on keyboard focus."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "apps/web/src/styles/global.css").read_text()


def test_timestamp_focus_visible_matches_hover():
    assert ".msg-time-btn:focus-visible" in CSS
    block = CSS.split(".msg-time-btn:focus-visible", 1)[1].split("}", 1)[0]
    assert "text-decoration: underline" in block
    assert "opacity: 1" in block
