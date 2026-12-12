"""Track (bc): row menu (⋯) button meets the 44px touch target."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "apps/web/src/styles/global.css").read_text()


def test_row_menu_button_touch_target():
    block = CSS.split(".conv-menu-btn {", 1)[1].split("}", 1)[0]
    assert "width: 44px" in block
    assert "height: 44px" in block
