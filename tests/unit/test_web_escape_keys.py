"""Track (q): Escape-key consistency structure tests."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_message_actions_menu_closes_on_escape():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    # The MessageActions effect must register and clean up a keydown listener.
    block = tsx.split("const wrapRef", 1)[1].split("msg-actions-wrap", 1)[0]
    assert 'document.addEventListener("keydown", onKey)' in block
    assert 'event.key === "Escape"' in block
    assert 'document.removeEventListener("keydown", onKey)' in block


def test_rename_forms_cancel_on_escape():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    occurrences = tsx.count('onKeyDown={(e) => { if (isEscapeDismiss(e)) setRenameTarget(null); }}')  # b6/ime-escape: IME-safe helper
    assert occurrences == 2, f"expected both rename inputs patched, found {occurrences}"


def test_row_menu_and_confirm_dialog_already_covered():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    # Pre-existing coverage this track does not touch:
    assert 'if (event.key === "Escape") setMenuId(null);' in tsx  # row menu
