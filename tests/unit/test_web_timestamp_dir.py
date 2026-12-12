"""Track (ao): bubble timestamps keep an LTR baseline under the Arabic RTL layout."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text()


def test_timestamp_button_is_ltr_in_arabic():
    # bubbleTimeDir maps ar -> "ltr" and leaves other locales untouched.
    m = re.search(r"export function bubbleTimeDir\(lang: string\)[\s\S]*?\n\}", TSX)
    assert m and '"ltr"' in m.group(0) and '"ar"' in m.group(0)
    # The per-bubble timestamp button carries the direction.
    assert "dir={bubbleTimeDir(lang)}" in TSX
    m2 = re.search(r'<button\s+type="button"\s+dir=\{bubbleTimeDir\(lang\)\}\s+className="msg-time msg-time-btn"', TSX)
    assert m2, "timestamp button should carry dir={bubbleTimeDir(lang)} next to its class"
