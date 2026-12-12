"""Track (p): message-load failure state + retry structure tests."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_failure_state_tracked():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "messagesError" in tsx
    assert "retryMessages" in tsx


def test_stale_messages_cleared_on_failure():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    # openConversation's catch must clear messages before flagging the error.
    # Track (aa) split the load into a variable to compute the unread divider.
    catch = tsx.split("setMessages(loaded);", 1)[1]
    assert "setMessages([]);\n      setMessagesError(true);" in catch


def test_failure_ui_rendered_with_alert_role():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert 'className="conv-load-fail" role="alert"' in tsx
    assert '{t("loadMessagesFailed")}' in tsx
    assert '{t("retryLoad")}' in tsx
    # Empty-chat hint must not show during a load failure.
    assert "messagesError ? (" in tsx


def test_i18n_keys_in_both_locales():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    for key in ["loadMessagesFailed", "retryLoad"]:
        assert t.count(key + ":") == 2, f"{key} must exist in both ar and en blocks"


def test_styles_present():
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    assert ".conv-load-fail" in css
