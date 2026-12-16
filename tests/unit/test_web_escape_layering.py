"""Track (bm): Escape layering - a handled Escape never also backs out of the chat."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONV = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text(encoding="utf-8")
ATTS = (ROOT / "apps/web/src/attachments/MessageAttachments.tsx").read_text(encoding="utf-8")


def test_screen_level_escape_skips_handled_events():
    assert 'e.key === "Escape" && !e.defaultPrevented && !e.isComposing' in CONV


def test_lightbox_marks_escape_handled():
    block = ATTS.split("function ImageLightbox", 1)[1]
    esc = block.split('e.key === "Escape"', 1)[1].split("}", 1)[0]
    assert "e.preventDefault();" in esc
    assert "onClose();" in esc


def test_msg_actions_menu_marks_escape_handled():
    block = CONV.split("function MessageActions", 1)[1]
    esc = block.split('event.key === "Escape"', 1)[1].split("}", 1)[0]
    assert "event.preventDefault();" in esc
    assert "onOpenChange(msgId, false);" in esc
