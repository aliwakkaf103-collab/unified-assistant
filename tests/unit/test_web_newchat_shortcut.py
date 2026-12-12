"""Track (ae): "n" starts a new chat when focus is outside text fields."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_shortcut_wiring_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert 'e.key.toLowerCase() === "n"' in tsx
    assert "inTextField" in tsx
    assert "e.isComposing" in tsx


def test_shortcut_guarded_against_typing():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert 'tag === "INPUT"' in tsx
    assert 'tag === "TEXTAREA"' in tsx
    assert "node.isContentEditable" in tsx
    # Starts a draft and shows the chat view, same as the + button.
    assert "startDraft();" in tsx
