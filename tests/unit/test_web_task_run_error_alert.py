"""A failed task run must announce itself to screen readers.

The task-run error panel renders only when a run fails; without role="alert"
assistive tech users never hear that the failure happened.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "screens" / "CoreScreens.tsx"


def test_task_run_error_has_alert_role():
    src = SRC.read_text(encoding="utf-8")
    marker = 'taskErrorGeneric'
    i = src.find(marker)
    assert i != -1
    div_open = src.rfind("<div", 0, i)
    assert 'role="alert"' in src[div_open:i], "task-run error container lacks role=alert"
