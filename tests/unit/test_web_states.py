import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"
KEYS = ["emptyTasks", "emptyUsage", "emptyAudit", "emptyActivity", "emptyChart", "emptyInstances",
        "emptyMemory", "emptyNotifications", "emptyInvites", "emptyAssets", "emptyIncidents"]


def test_empty_keys_exist_in_both_languages_and_are_used():
    tr = (SRC / "i18n/translations.ts").read_text()
    screens = "".join(p.read_text() for p in (SRC / "screens").glob("*.tsx"))
    for k in KEYS:
        assert tr.count(f"    {k}:") == 2, k
        assert f't("{k}")' in screens, k


def test_tables_hide_when_empty_and_show_message():
    css = (SRC / "styles/global.css").read_text()
    assert ".table-wrap[hidden]" in css
    s = (SRC / "screens/CoreScreens.tsx").read_text() + (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert len(re.findall(r'table-wrap" hidden=\{', s)) == 3


def test_no_generic_empty_state_left_in_screens():
    screens = "".join(p.read_text() for p in (SRC / "screens").glob("*.tsx"))
    assert 't("emptyState")' not in screens
