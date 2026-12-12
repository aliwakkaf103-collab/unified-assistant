"""Track (t): drag-and-drop attachments structure tests."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_drop_handlers_wired_on_chat():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "onDragEnter={handleDragEnter}" in tsx
    assert "onDragOver={handleDragOver}" in tsx
    assert "onDragLeave={handleDragLeave}" in tsx
    assert "onDrop={handleDrop}" in tsx


def test_drop_feeds_existing_pipeline():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "addAttachmentFiles(files)" in tsx
    assert 'includes("Files")' in tsx  # only file drags, not text drags


def test_overlay_uses_depth_counter():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "dragDepthRef" in tsx
    assert "conv-drop-overlay" in tsx
    assert '{t("dropFilesHint")}' in tsx


def test_i18n_key_in_both_locales():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    assert t.count("dropFilesHint:") == 2


def test_styles_present():
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    for sel in [".conv-chat-drop", ".conv-drop-overlay", ".conv-drop-hint"]:
        assert sel in css
