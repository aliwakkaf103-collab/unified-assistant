"""Track (am): pasting files into the composer attaches them."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_paste_handler_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "onPaste={(e) => {" in tsx
    assert "e.clipboardData?.files" in tsx
    assert "addAttachmentFiles(files)" in tsx


def test_text_only_paste_untouched():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    # preventDefault only fires when files are present, so text paste still works.
    assert "if (!files.length) return;" in tsx
