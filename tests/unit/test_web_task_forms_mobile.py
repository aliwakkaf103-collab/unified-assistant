import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps/web/src"
CSS = (WEB / "styles/global.css").read_text(encoding="utf-8")
CORE = (WEB / "screens/CoreScreens.tsx").read_text(encoding="utf-8")


def test_task_forms_stack_on_phones():
    assert CORE.count('className="task-form"') == 2
    assert re.search(r"@media \(max-width: 480px\) {\s*\.task-form {\s*flex-wrap: wrap;\s*}\s*\.task-form \.input {\s*flex: 1 1 100%;\s*}\s*\.task-form \.btn {\s*flex: 1 1 100%;", CSS)
