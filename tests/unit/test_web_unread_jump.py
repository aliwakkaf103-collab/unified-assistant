"""Track (ab): land on the unread divider when opening an unread conversation."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_unread_jump_wiring_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "unreadJumpDoneRef" in tsx
    assert 'box.querySelector(".conv-unread-divider")' in tsx
    assert "unreadDividerId, view" in tsx or "unreadDividerId," in tsx


def test_jump_once_per_open_and_retries():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "unreadJumpDoneRef.current = true" in tsx
    assert "unreadJumpDoneRef.current = false" in tsx
    assert "requestAnimationFrame(jump)" in tsx
    # forceScroll must not yank the view to the bottom afterwards.
    assert "forceScrollRef.current = false" in tsx
