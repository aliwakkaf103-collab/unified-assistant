"""Track (as): clamped long messages fade at the cut so truncation reads clearly."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "apps/web/src/styles/global.css").read_text()


def test_clamped_message_fades():
    block = CSS.split(".msg-text-clamped {", 1)[1].split("}", 1)[0]
    assert "-webkit-mask-image: linear-gradient" in block
    assert "mask-image: linear-gradient" in block
