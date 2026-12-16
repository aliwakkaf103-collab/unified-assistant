"""Track (bh): ArrowUp/ArrowDown navigate search hits; Enter opens the active one."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text(encoding="utf-8")
CSS = (ROOT / "apps/web/src/styles/global.css").read_text(encoding="utf-8")


def test_arrow_keys_move_active_hit():
    assert 'e.key === "ArrowDown" || e.key === "ArrowUp"' in TSX
    # Clamped at both ends: no wrap-around off the list.
    assert "Math.min(i + 1, count - 1)" in TSX
    assert "Math.max(i - 1, 0)" in TSX
    # Arrows never move the caret out of the input or scroll the page.
    assert "e.preventDefault();" in TSX


def test_active_hit_resets_on_new_results():
    assert "setActiveHit(0);" in TSX


def test_active_hit_rendered_with_id_class_and_aria():
    assert "id={`conv-hit-${h.conversation_id}`}" in TSX
    assert 'conv-hit-active' in TSX
    assert "aria-activedescendant={hits && hits[activeHit] ? `conv-hit-${hits[activeHit].conversation_id}` : undefined}" in TSX


def test_active_hit_style():
    assert ".conv-hit-active" in CSS
