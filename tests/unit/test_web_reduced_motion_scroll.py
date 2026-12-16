"""W08: programmatic smooth scrolls respect prefers-reduced-motion."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text()


def test_no_hardcoded_smooth_scroll_in_web_src():
    for p in (ROOT / "apps/web/src").rglob("*.ts*"):
        if p.name.endswith(".test.ts") or p.name == "motion.ts":
            continue
        assert 'behavior: "smooth"' not in p.read_text(), p


def test_scroll_to_latest_uses_motion_helper():
    assert 'import { scrollBehavior } from "../motion";' in TSX
    assert "behavior: scrollBehavior()" in TSX
