"""Polish L: chat scroll UX (scroll-to-bottom pill, new-below indicator)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_scroll_state_tracked():
    screen = (WEB / "screens" / "ConversationsScreen.tsx").read_text()
    assert "showScrollBottom" in screen
    assert "newBelow" in screen
    assert "onScroll={handleMessagesScroll}" in screen


def test_near_bottom_autoscroll_else_keep_place():
    screen = (WEB / "screens" / "ConversationsScreen.tsx").read_text()
    assert "nearBottom" in screen
    assert "scrollHeight - box.scrollTop - box.clientHeight" in screen
    # Scrolled-up users keep their place and get an indicator instead.
    assert "setNewBelow(true)" in screen


def test_own_send_forces_scroll_to_latest():
    screen = (WEB / "screens" / "ConversationsScreen.tsx").read_text()
    assert "forceScrollRef.current = true" in screen
    assert "forceScrollRef.current || nearBottom" in screen


def test_search_highlight_still_wins():
    screen = (WEB / "screens" / "ConversationsScreen.tsx").read_text()
    assert 'document.getElementById(`msg-${highlightId}`)' in screen
    assert 'scrollIntoView({ block: "center" })' in screen


def test_opening_conversation_forces_latest_unless_search_target():
    screen = (WEB / "screens" / "ConversationsScreen.tsx").read_text()
    assert "if (!targetMessageId) forceScrollRef.current = true;" in screen


def test_pill_button_localized_and_styled():
    screen = (WEB / "screens" / "ConversationsScreen.tsx").read_text()
    assert "scroll-bottom-btn" in screen
    assert "scrollToLatest" in screen and "newMessagesBelow" in screen
    translations = (WEB / "i18n" / "translations.ts").read_text()
    assert translations.count("scrollToLatest:") == 2
    assert translations.count("newMessagesBelow:") == 2
    css = (WEB / "styles" / "global.css").read_text()
    assert ".scroll-bottom-btn" in css and ".scroll-bottom-new" in css
