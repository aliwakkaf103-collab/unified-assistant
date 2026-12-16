"""Track (m): message day dividers + bubble timestamps structure tests."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_day_helpers_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "export function dayLabel" in tsx
    assert "export function bubbleTime" in tsx
    assert "dayKey" in tsx


def test_day_divider_rendered_between_days():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "showDivider" in tsx
    assert 'className="msg-day"' in tsx
    assert 'role="separator"' in tsx


def test_bubble_time_rendered():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    # Track (y) turned the timestamp into a tappable button that toggles the full date.
    assert "msg-time msg-time-btn" in tsx
    assert "bubbleTime(m.created_at, lang)" in tsx


def test_i18n_day_keys_in_both_locales():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    for key in ["dayToday", "dayYesterday"]:
        assert t.count(key + ":") == 2, f"{key} must exist in both ar and en blocks"


def test_styles_present():
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    assert ".msg-day-label" in css
    assert ".msg-time" in css
