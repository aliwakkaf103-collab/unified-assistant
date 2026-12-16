"""Track (bm): lightbox a11y - 44px close target, Tab kept inside the modal."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/attachments/MessageAttachments.tsx").read_text(encoding="utf-8")
CSS = (ROOT / "apps/web/src/styles/global.css").read_text(encoding="utf-8")


def test_close_button_touch_target_44px():
    block = CSS.split(".lightbox-close {", 1)[1].split("}", 1)[0]
    assert "width: 44px;" in block
    assert "height: 44px;" in block


def test_tab_stays_inside_modal():
    # The close button is the dialog's only control: Tab cycles back to it
    # instead of leaking focus into the dimmed background.
    assert 'e.key === "Tab"' in TSX
    assert "e.preventDefault();" in TSX
    assert "closeRef.current?.focus();" in TSX
