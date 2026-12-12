"""Track (bd): per-message actions button meets the 44px touch target."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "apps/web/src/styles/global.css").read_text()


def test_actions_button_touch_target():
    block = CSS.split(".msg-actions-btn {", 1)[1].split("}", 1)[0]
    assert "width: 44px" in block
    assert "height: 44px" in block
    # Negative margin keeps the visual footprint at the old 24px glyph size.
    assert "margin: -10px" in block


def test_menu_repositioned_below_grown_trigger():
    block = CSS.split(".msg-actions-menu {", 1)[1].split("}", 1)[0]
    assert "top: 38px" in block
