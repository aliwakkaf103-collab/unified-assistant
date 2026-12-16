from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_task_cancel_dialog_uses_cancel_copy_not_delete_copy():
    """Cancelling a task showed the permanent-delete message; it needs its own copy."""
    s = (SRC / "screens/CoreScreens.tsx").read_text()
    cancel_block = s[s.index("open={cancelTarget !== null}"):]
    cancel_block = cancel_block[:cancel_block.index("onCancel")]
    assert 't("confirmCancelTaskMsg")' in cancel_block
    assert 't("confirmDeleteMsg")' not in cancel_block


def test_cancel_task_message_key_in_both_languages():
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("confirmCancelTaskMsg:") == 2
