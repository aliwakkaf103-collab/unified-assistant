"""Track (at): Escape outside a text field backs out of the chat to the list."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text()


def test_escape_backs_out_of_chat():
    m = re.search(r'if \(e\.key === "Escape" && !e\.defaultPrevented && !e\.isComposing && !inTextField\(e\.target\) && view === "chat"\) \{([\s\S]*?)\n      \}', TSX)
    assert m, "no top-level Escape handler"
    body = m.group(1)
    assert "saveDraft()" in body and 'setView("list")' in body
    # Draft flush comes before the view switch, same as the Back button.
    assert body.index("saveDraft()") < body.index('setView("list")')
