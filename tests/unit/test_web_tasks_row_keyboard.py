from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_task_row_expand_is_keyboard_accessible():
    """Task rows expanded only via <tr onClick>; keyboard/AT users had no way
    to open a task's result. The title is now a real button with aria-expanded."""
    s = (SRC / "screens/CoreScreens.tsx").read_text()
    assert "aria-expanded={expanded}" in s
    assert 'className="task-expand-toggle"' in s  # reconciled: b3/task-row-a11y canonical (main ruling)
    assert "e.stopPropagation(); setExpandedId(" in s
