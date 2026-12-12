"""Track (n): per-conversation composer draft persistence structure tests."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_draft_storage_keyed_per_conversation():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "readDraft" in tsx and "writeDraft" in tsx
    assert "draftConvRef" in tsx
    assert "contentRef" in tsx


def test_draft_saved_and_restored_on_switch():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "writeDraft(prev, draft)" in tsx
    assert "setContent(draftFor(next))" in tsx
    assert "readDraft(id)" in tsx
    assert '|| "new"' in tsx  # the unsaved new-chat draft has its own key


def test_draft_cleared_on_send():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "function clearDraft(" in tsx
    assert tsx.count("clearDraft(") >= 3  # definition + handleSend + retry path


def test_empty_draft_not_stored():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "writeDraft(prev, draft)" in tsx
    assert "removeDraft(id)" in tsx
