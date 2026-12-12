"""Track (j): conversation list polish structure tests."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_relative_time_plural_keys_in_both_locales():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    for key in ["agoNow", "agoMinute1", "agoMinutes2", "agoMinutesFew", "agoMinutesMany",
                "agoHour1", "agoHours2", "agoHoursFew", "agoHoursMany"]:
        assert t.count(key + ":") == 2, f"{key} must exist in both ar and en blocks"


def test_relative_time_uses_plural_forms_and_western_digits():
    core = (WEB / "screens" / "CoreScreens.tsx").read_text(encoding="utf-8")
    digits = (WEB / "screens" / "digits.ts").read_text(encoding="utf-8")
    assert "localizeDigits" in core
    assert "Western digits" in digits
    assert '"agoMinutesFew"' in core and '"agoMinutesMany"' in core
    assert '"agoHoursFew"' in core and '"agoHoursMany"' in core
    # Old abbreviated forms are gone.
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    assert "agoMinutes:" not in t
    assert "agoHours:" not in t


def test_active_conversation_highlight():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "conv-row-active" in tsx
    assert 'aria-current={selectedId === id ? "true" : undefined}' in tsx
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    assert ".conv-row-active .conv-row-btn" in css


def test_row_long_press_opens_menu():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "rowLongPressProps" in tsx
    assert "onContextMenu" in tsx
    assert "setMenuId(id), 500" in tsx
