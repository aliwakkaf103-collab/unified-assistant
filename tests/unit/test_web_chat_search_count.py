"""Track (ba): in-chat search match count uses Eastern digits + LTR baseline."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text()


def test_chat_search_count_localized():
    m = re.search(r'className="conv-chat-search-count"([^>]*)>([\s\S]*?)</span>\n', TSX)
    assert m, "chat search count badge not found"
    assert "dir={bubbleTimeDir(lang)}" in m.group(1)
    assert "localizeDigits(visibleMessages.length, lang)" in m.group(2)
