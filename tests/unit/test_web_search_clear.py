"""Track (v): search-input clear/Escape + transcript button no-wrap fix."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_search_clear_button_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "conv-search-clear" in tsx
    assert 't("clearSearch")' in tsx
    assert "searchInputRef" in tsx


def test_escape_clears_query():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert 'if (!isEscapeDismiss(e)) return;' in tsx  # b6/ime-escape: IME-safe helper
    assert 'setQuery("")' in tsx


def test_transcript_button_no_wrap_class():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "icon-btn icon-btn-auto" in tsx
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    assert ".icon-btn-auto" in css
    assert "white-space: nowrap" in css


def test_i18n_key_present():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    assert t.count("clearSearch:") == 2, "clearSearch must exist in both ar and en blocks"
