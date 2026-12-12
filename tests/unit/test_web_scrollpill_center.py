"""Track (av): scroll-to-bottom pill is physically centered (RTL-safe)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "apps/web/src/styles/global.css").read_text()


def test_scroll_pill_uses_physical_centering():
    block = CSS.split(".scroll-bottom-btn {", 1)[1].split("}", 1)[0]
    # translateX(-50%) with inset-inline-start flips off-center under RTL;
    # the pill must anchor on the physical left edge instead.
    assert "left: 50%;" in block
    decls = "\n".join(l for l in block.splitlines() if not l.strip().startswith("/*"))
    assert "inset-inline-start" not in decls
