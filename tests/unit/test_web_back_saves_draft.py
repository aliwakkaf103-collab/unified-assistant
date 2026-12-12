"""Track (aq): Back from a chat persists the composer draft for the list badge."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text()


def test_back_button_flushes_draft_before_listing():
    m = re.search(r'className="conv-back" onClick=\{\(\) => \{([^}]*)\}\}', TSX)
    assert m, "conv-back onClick not found"
    body = m.group(1)
    # Back must flush the current draft into storage (bumping draftsVersion) so
    # the list's draft badge reflects it without opening another conversation.
    assert "saveDraft()" in body and 'setView("list")' in body
    assert body.index("saveDraft()") < body.index('setView("list")')
