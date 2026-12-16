from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src/subscriber"


def test_task_cells_set_text_direction():
    """Mixed-language task titles and a raw ISO timestamp inherited the page
    direction; titles now isolate (dir=auto) and the timestamp pins LTR."""
    s = (SRC / "SubscriberTasksPanel.tsx").read_text()
    assert 'dir="auto">{String(task.title || "")}</td>' in s
    assert 'dir="ltr">{formatDateTime(task.created_at, lang)}</td>' in s  # reconciled: b2 formatDateTime + b4 dir pinning
