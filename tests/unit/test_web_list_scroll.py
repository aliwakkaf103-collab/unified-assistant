"""Track (s): conversation-list scroll restore structure tests."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_list_scroll_state_and_save():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "listScrollRef" in tsx
    assert "function saveListScroll()" in tsx
    assert "saveListScroll();" in tsx  # called from openConversation before selecting


def test_restore_effect_on_list_view():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert 'if (view !== "list") return undefined;' in tsx
    assert "window.scrollTo(0, saved.top)" in tsx
    assert "saved.el.scrollTop = saved.top" in tsx


def test_restore_retries_until_layout_settles():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    # The first frame can still carry the immersive chat layout (clamps scroll to 0).
    assert "attempts < 8" in tsx
    assert "requestAnimationFrame(apply)" in tsx
    assert "cancelAnimationFrame" in tsx
