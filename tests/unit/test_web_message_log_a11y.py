"""Track (ak): the message list is a polite live log for screen readers."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_log_role_and_live_region():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert 'className="conv-messages" ref={messagesRef} onScroll={handleMessagesScroll} role="log" aria-live="polite" aria-atomic="false" aria-relevant="additions"' in tsx
    assert 'aria-label={t("messageLog")}' in tsx


def test_i18n_key_present():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    assert t.count("messageLog:") == 2, "messageLog must exist in both ar and en blocks"
