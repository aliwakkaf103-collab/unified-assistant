"""Track (bg): Enter in conversation search opens the top hit."""
from pathlib import Path

TSX = (Path(__file__).resolve().parents[2] / "apps" / "web" / "src" / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")


def test_enter_opens_first_hit():
    assert 'e.key === "Enter"' in TSX
    # Track (bh) generalised the target to the keyboard-active hit, defaulting to the top one.
    assert "(hits || [])[activeHit] ?? (hits || [])[0]" in TSX
    assert "openConversation(target.conversation_id, target.message_id)" in TSX
    # No accidental form submit / newline.
    assert "e.preventDefault();" in TSX


def test_enter_without_hits_is_a_noop():
    # The open call stays guarded behind a real hit (anchor on the search input:
    # the composer textarea has its own earlier Enter handler).
    # The open call is guarded behind a real hit, regardless of handler layout.
    after = TSX.split("const target = (hits || [])[activeHit]", 1)[1]
    assert after.index("if (target)") < after.index("openConversation(")


def test_escape_behavior_kept():
    assert 'if (!isEscapeDismiss(e)) return;' in TSX  # b6/ime-escape: IME-safe helper
    assert 'if (query) setQuery("");' in TSX
    assert "else searchInputRef.current?.blur();" in TSX
