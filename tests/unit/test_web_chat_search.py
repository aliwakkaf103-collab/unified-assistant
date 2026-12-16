"""Track (aj): in-conversation search filters loaded bubbles."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_search_wiring_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "chatSearchOpen" in tsx
    assert "visibleMessages" in tsx
    assert 't("searchInConv")' in tsx
    assert "conv-chat-search" in tsx


def test_filter_is_case_insensitive_on_content():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    # B044: the filter moved into conversationsMemo.filterMessages (memoized in the screen).
    memo = (WEB / "screens" / "conversationsMemo.ts").read_text(encoding="utf-8")
    assert "toLowerCase().includes(needle)" in memo and "q.toLowerCase()" in memo
    assert "filterMessages(messages, chatQueryTrim)" in tsx
    # Render and day-divider logic both use the filtered list.
    assert "visibleMessages.map((m, i)" in tsx
    assert "dayKey(visibleMessages[i - 1].created_at)" in tsx


def test_escape_closes_and_clears():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert 'setChatQuery("");' in tsx
    assert "setChatSearchOpen(false)" in tsx


def test_i18n_key_present():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    assert t.count("searchInConv:") == 2, "searchInConv must exist in both ar and en blocks"
