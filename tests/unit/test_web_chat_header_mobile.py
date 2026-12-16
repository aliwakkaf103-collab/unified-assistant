import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[2] / "apps/web/src/styles/global.css").read_text(encoding="utf-8")


def test_chat_title_gets_its_own_row_on_phones():
    m = re.search(r"@media \(max-width: 480px\) {\s*\.conv-header {\s*flex-wrap: wrap;\s*}\s*\.conv-header \.conv-title {\s*order: 1;\s*flex: 1 1 100%;", CSS)
    assert m, "phone header must wrap and push the title to a full-width row"
