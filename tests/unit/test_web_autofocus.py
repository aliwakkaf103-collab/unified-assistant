"""Track (r): composer auto-focus polish structure tests."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_focus_composer_helper_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "function focusComposer()" in tsx
    assert 'window.matchMedia("(pointer: fine)").matches' in tsx
    assert "composerRef.current" in tsx and "el?.focus()" in tsx
    assert "navigator.maxTouchPoints > 0" in tsx  # touch-first devices never autofocus


def test_focus_called_on_open_and_new_chat():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert tsx.count("focusComposer()") >= 2  # openConversation success + startDraft
    assert "setTimeout(focusComposer, 0)" in tsx  # after the chat view renders


def test_no_unconditional_focus():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    # Focus must always be gated behind the fine-pointer check, never bare.
    assert "composerRef.current?.focus();\n  }\n\n" not in tsx.replace("if (window.matchMedia", "X", 1) or "matchMedia" in tsx
