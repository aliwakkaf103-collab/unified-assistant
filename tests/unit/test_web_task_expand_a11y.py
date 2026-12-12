"""Keyboard access for the tasks-table expand toggle.

Found 2026-12-03: the tasks table in CoreScreens expanded a task's detail row
only via <tr onClick>, so keyboard and screen-reader users had no way to reach
task results. The title cell now holds a real button with aria-expanded and
aria-controls pointing at the detail row, labelled in both languages.
"""
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_task_row_expand_is_keyboard_operable():
    s = (SRC / "screens/CoreScreens.tsx").read_text()
    assert 'className="task-expand-toggle"' in s
    assert "aria-expanded={expanded}" in s
    assert "aria-controls={`task-detail-${String(tk.id)}`}" in s
    assert 'id={`task-detail-${String(tk.id)}`}' in s
    assert 't("taskToggleDetails")' in s


def test_task_toggle_details_translated_in_both_languages():
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("taskToggleDetails:") == 2
