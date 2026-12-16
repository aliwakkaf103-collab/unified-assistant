import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[2] / "apps/web/src/styles/global.css").read_text(encoding="utf-8")


def test_phone_text_controls_are_16px():
    """Fields under 16px make iOS Safari zoom in on focus."""
    media = CSS.split("@media (max-width: 768px) {", 1)[1]
    m = re.search(r"\.input,\s*\.select,\s*\.textarea,\s*\.project-pill\s*{\s*font-size:\s*16px;", media)
    assert m, "mobile block must set 16px on .input/.select/.textarea/.project-pill"
