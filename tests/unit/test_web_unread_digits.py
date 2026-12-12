"""Track (az): unread-count badge uses Eastern Arabic digits in Arabic."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text()
CORE = (ROOT / "apps/web/src/screens/digits.ts").read_text()


def test_unread_badge_localizes_digits():
    assert "export function localizeDigits" in CORE
    assert 'import { localizeDigits, relativeTime } from "./CoreScreens";' in TSX
    bodies = re.findall(r'className="conv-unread"[^>]*>([^<]+)</span>', TSX)
    assert bodies, "conv-unread badge not found"
    # The conversation-list badge localizes its count (search-hit badges use hitConv).
    assert any("localizeDigits(Number(c.unread_count), lang)" in b for b in bodies)
    assert any("localizeDigits(9, lang)" in b for b in bodies)
