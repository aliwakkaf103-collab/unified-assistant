"""Track (bf): attachment-chip action buttons get real touch targets."""
from pathlib import Path

CSS = (Path(__file__).resolve().parents[2] / "apps" / "web" / "src" / "styles" / "global.css").read_text(encoding="utf-8")


def test_attach_remove_has_expanded_hit_area():
    assert ".attach-remove::before" in CSS
    assert "inset: -13px;" in CSS  # 18px glyph + 2x13px = 44px tap target
    assert "position: relative;" in CSS


def test_attach_retry_min_target_size():
    block = CSS.split(".attach-retry {", 1)[1].split("}", 1)[0]
    assert "min-height: 24px;" in block
    assert "padding: 3px 10px;" in block
