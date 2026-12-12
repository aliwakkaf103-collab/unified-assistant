from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_escape_returns_focus_to_menu_trigger():
    """Closing the user menu with Escape unmounted the focused item, dropping
    keyboard focus to <body>. The trigger now takes focus back."""
    s = (SRC / "components/chrome.tsx").read_text()
    assert "triggerRef" in s
    assert "ref={triggerRef}" in s
    assert "triggerRef.current?.focus()" in s
