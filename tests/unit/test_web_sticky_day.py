"""Track (ag): day divider pill stays pinned while its messages scroll."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_day_divider_sticky():
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    block = css.split(".msg-day {", 1)[1].split("}", 1)[0]
    assert "position: sticky" in block
    assert "top:" in block
    assert "z-index" in block


def test_day_label_pill_opaque():
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    block = css.split(".msg-day-label {", 1)[1].split("}", 1)[0]
    # The pill must stay opaque so scrolled-under text does not show through.
    assert "background:" in block
