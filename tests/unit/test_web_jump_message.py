"""Track (z): jump-to-message robustness (frame retry) + fading flash."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_jump_retries_across_frames():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "requestAnimationFrame(jump)" in tsx
    assert "offCenter > 24" in tsx
    assert "frames < 8" in tsx


def test_flash_fades_via_animation():
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    assert "msg-flash-ring" in css
    assert "@keyframes msg-flash-ring" in css
    assert "forwards" in css
