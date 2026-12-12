"""Track (ad): Ctrl/Cmd+K focuses the conversation search box."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_shortcut_wiring_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "onSearchShortcut" in tsx
    assert "(e.ctrlKey || e.metaKey)" in tsx
    assert 'e.key.toLowerCase() === "k"' in tsx
    assert "e.preventDefault()" in tsx


def test_shortcut_focuses_search_from_list_view():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert 'setView("list");' in tsx
    assert "searchInputRef.current?.focus()" in tsx
    assert 'window.addEventListener("keydown", onSearchShortcut)' in tsx
    assert 'window.removeEventListener("keydown", onSearchShortcut)' in tsx
