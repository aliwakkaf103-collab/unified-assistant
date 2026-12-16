"""Track (be): search-hit rows mirror list-row status signals (draft chip + unread badge)."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_search_hit_rows_show_unread_badge_from_loaded_conversations():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "conversations.find((c) => String(c.id) === h.conversation_id)" in tsx
    assert "Number(hitConv.unread_count || 0) > 0" in tsx
    # Same suppression as the list: no badge on the open conversation.
    assert "selectedId !== h.conversation_id" in tsx
    # Same Eastern-digit rendering as the list badge.
    assert "localizeDigits(Number(hitConv.unread_count), lang)" in tsx


def test_search_hit_rows_show_draft_chip():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "readDraft(String(h.conversation_id))" in tsx
    assert 'className="conv-draft-chip"' in tsx
    # Draft reads re-run when any draft changes.
    assert "void draftsVersion" in tsx


def test_draft_badge_key_in_both_locales():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    assert t.count("draftBadge:") == 2, "draftBadge must exist in both ar and en blocks"


def test_draft_chip_style():
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    assert ".conv-draft-chip" in css
