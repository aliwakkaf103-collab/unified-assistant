"""Track (y): tap a bubble's timestamp to toggle the full date."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_full_time_formatter_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "export function bubbleFullTime" in tsx
    assert "toLocaleDateString" in tsx
    # Deterministic Eastern digits in Arabic, same discipline as bubbleTime.
    assert "ar-u-nu-latn" in tsx  # Western digits everywhere


def test_toggle_wiring_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "fullTimeMsgs" in tsx
    assert "toggleFullTime" in tsx
    assert "msg-time-btn" in tsx


def test_button_css_keeps_timestamp_look():
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    assert ".msg-time-btn" in css


def test_i18n_key_present():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    assert t.count("toggleFullTime:") == 2, "toggleFullTime must exist in both ar and en blocks"
