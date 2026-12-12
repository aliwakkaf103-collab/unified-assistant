"""Track (aa): unread-run divider in the message list."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_divider_wiring_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "unreadDividerId" in tsx
    assert "conv-unread-divider" in tsx
    # Only when the unread run starts inside the loaded window.
    assert "unread < loaded.length" in tsx


def test_divider_uses_unread_count_from_list():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "loaded[loaded.length - unread].id" in tsx


def test_divider_css_present():
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    assert ".conv-unread-divider" in css


def test_i18n_key_present():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    assert t.count("unreadMessages:") == 2, "unreadMessages must exist in both ar and en blocks"


def test_divider_sticky_below_day_pill():
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    block = css.split(".conv-unread-divider {", 1)[1].split("}", 1)[0]
    assert "position: sticky" in block
    assert "top: 40px" in block
    # Opaque backdrop so scrolled-under bubbles do not show through the rule gaps.
    assert "background:" in block
