"""Track (ay): per-message actions button becomes visible on keyboard focus."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "apps/web/src/styles/global.css").read_text()


def test_actions_button_visible_on_focus():
    # Base state keeps the button at opacity 0 (revealed on hover); keyboard
    # focus must reveal it too.
    base = CSS.split(".msg-actions-btn {", 1)[1].split("}", 1)[0]
    assert "opacity: 0;" in base
    assert ".msg-actions-btn:focus-visible" in CSS
    block = CSS.split(".msg-actions-btn:focus-visible", 1)[1].split("}", 1)[0]
    assert "opacity: 1 !important" in block
