"""Track (ap): jump-target flash stays visible under prefers-reduced-motion."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "apps/web/src/styles/global.css").read_text()
TSX = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text()


def test_reduced_motion_keeps_static_flash_ring():
    m = re.search(r"@media \(prefers-reduced-motion: reduce\) \{([\s\S]*?)\n\}", CSS)
    assert m, "reduced-motion media block missing"
    block = m.group(1)
    # Inside the block, msg-flash keeps a static ring instead of a crushed animation.
    assert ".msg-flash" in block
    assert "animation: none !important;" in block
    assert "var(--focus-ring)" in block


def test_static_flash_is_cleared_after_a_delay():
    # Reduced motion: the highlight state clears itself after a timeout so the
    # ring does not stick forever.
    assert 'matchMedia("(prefers-reduced-motion: reduce)")' in TSX
    m = re.search(r"prefers-reduced-motion: reduce[\s\S]{0,300}?setTimeout\(\(\) => setHighlightId\(null\), 4000\)", TSX)
    assert m, "expected a 4s timeout clearing highlightId under reduced motion"
