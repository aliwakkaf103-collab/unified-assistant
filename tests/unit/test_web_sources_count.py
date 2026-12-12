"""Track (bb): sources toggle count uses Eastern digits + LTR baseline."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text()


def test_sources_toggle_count_localized():
    m = re.search(r'className="msg-sources-toggle"[\s\S]*?</button>', TSX)
    assert m, "sources toggle not found"
    block = m.group(0)
    assert "localizeDigits(sources.length, lang)" in block
    assert "dir={bubbleTimeDir(lang)}" in block
