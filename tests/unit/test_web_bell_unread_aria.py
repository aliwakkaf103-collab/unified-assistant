from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_bell_button_announces_unread_count():
    """The badge was a bare number; the button's accessible name now carries it."""
    s = (SRC / "components/chrome.tsx").read_text()
    assert 't("notifBellUnread").replace("{n}", localizeDigits(unreadCount, lang))' in s
    assert 'className="bell-badge" aria-hidden="true"' in s


def test_bell_unread_key_in_both_languages():
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("notifBellUnread:") == 2
