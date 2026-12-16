from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_tasks_table_localized():
    s = (SRC / "screens/CoreScreens.tsx").read_text()
    for h in ("Title", "Type", "Status", "Actions"):
        assert f"<th>{h}</th>" not in s and f'data-label="{h}"' not in s
    assert "JSON.stringify(err)" not in s and ' tokens</Badge>' not in s
    assert "TASK_STATUS_KEYS" in s
    t = (SRC / "i18n/translations.ts").read_text()
    for k in ("colTitle", "statusQueued", "taskErrorGeneric", "taskStepOk"):
        assert t.count(k + ":") == 2
