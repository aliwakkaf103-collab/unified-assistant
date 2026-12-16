"""Track (i): message actions (copy, retry failed send) structure tests."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_message_actions_component_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "function MessageActions" in tsx
    assert "copyToClipboard" in tsx
    assert "msg-actions-menu" in tsx


def test_failed_send_retry_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "failedSend" in tsx
    assert "retryFailedSend" in tsx
    assert "msg-failed" in tsx


def test_long_press_and_context_menu_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "bubbleLongPressProps" in tsx
    assert "onContextMenu" in tsx
    assert "setTimeout" in tsx


def test_no_message_delete():
    # No delete endpoint exists in the API; the menu must not offer one.
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "deleteMessage" not in tsx
    assert '/messages", { method: "DELETE"' not in tsx


def test_i18n_keys_present():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    for key in ["messageActions", "copyMessage", "copiedMsg", "retrySend", "sendFailed", "dismissFailed"]:
        assert t.count(key + ":") == 2, f"{key} must exist in both ar and en blocks"
