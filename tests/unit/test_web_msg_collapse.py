"""Track (x): long-message collapse with show more/less toggle."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_collapse_wiring_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "LONG_MSG_CHARS" in tsx
    assert "msg-text-clamped" in tsx
    assert "toggleMsgExpanded" in tsx
    assert "expandedMsgs" in tsx


def test_toggle_button_labels():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert 't("showMore")' in tsx
    assert 't("showLess")' in tsx
    assert "msg-more-btn" in tsx


def test_clamp_css_present():
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    assert ".msg-text-clamped" in css
    assert "-webkit-line-clamp" in css
    assert ".msg-more-btn" in css


def test_i18n_keys_present():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    for key in ["showMore", "showLess"]:
        assert t.count(key + ":") == 2, f"{key} must exist in both ar and en blocks"
