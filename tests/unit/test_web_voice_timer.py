"""Track (bj): elapsed-time feedback while voice recording."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/voice/VoiceRecorderButton.tsx").read_text(encoding="utf-8")
CSS = (ROOT / "apps/web/src/styles/global.css").read_text(encoding="utf-8")


def test_elapsed_timer_ticks_while_recording():
    assert 'const [elapsed, setElapsed] = useState(0);' in TSX
    assert 'if (phase !== "recording")' in TSX
    assert "window.setInterval(" in TSX
    assert "window.clearInterval(id)" in TSX  # cleaned up on stop/unmount


def test_timer_rendered_only_while_recording():
    assert 'phase === "recording" && (' in TSX
    assert 'className="voice-mic-timer"' in TSX
    assert 'dir="ltr"' in TSX  # m:ss keeps digit order under RTL
    # Eastern Arabic digits in Arabic, like every other user-visible number.
    assert "padStart(2" in TSX  # Western digits everywhere


def test_timer_style():
    assert ".voice-mic-timer" in CSS


def test_sr_only_utility_defined():
    # The recorder's status span must stay screen-reader-only; the class was
    # missing and the text leaked into the visible button.
    assert ".sr-only" in CSS
    assert "clip: rect(0 0 0 0);" in CSS
