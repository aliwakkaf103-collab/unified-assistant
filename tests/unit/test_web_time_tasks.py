from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_time_tasks():
    s = (SRC / "subscriber/SubscriberTasksPanel.tsx").read_text()
    assert 'String(task.created_at || "").slice(0, 19)' not in s and "formatDateTime(task.created_at, lang)" in s
