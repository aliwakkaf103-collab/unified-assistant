"""Track (aw): mic and voice-play buttons give physical press feedback."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "apps/web/src/styles/global.css").read_text()


def test_voice_buttons_press_feedback():
    assert ".voice-mic-btn:not(:disabled):active" in CSS
    assert ".voice-play-btn:not(:disabled):active" in CSS
    block = CSS.split(".voice-mic-btn:not(:disabled):active", 1)[1].split("}", 2)[0]
    assert "transform: scale(0.92)" in block
