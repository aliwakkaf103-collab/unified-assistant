"""Escape with a row menu open closes the menu only, keeping the search query.

Found 2026-12-03 (chat-surface scout): with a conversation-row menu open and
focus back in the conversation search box, Escape fired both the menu's
document-level close and the search input's own clear. React's onKeyDown runs
before the document listener, so the query was lost before the menu handler
could mark the event. The input now yields Escape whenever a row menu is open.
"""
from pathlib import Path

TSX = (Path(__file__).resolve().parents[2] / "apps/web/src/screens/ConversationsScreen.tsx").read_text(encoding="utf-8")


def test_search_input_yields_escape_to_open_row_menu() -> None:
    anchor = 'if (!isEscapeDismiss(e)) return;'  # b6/ime-escape: IME-safe helper
    block = TSX[TSX.index(anchor):]
    block = block[:block.index("}}")]
    assert "if (menuId !== null) return;" in block
    # The guard runs before the clear, not after.
    assert block.index("if (menuId !== null) return;") < block.index('if (query) setQuery("");')


def test_row_menu_still_closes_on_escape() -> None:
    assert 'if (event.key === "Escape") setMenuId(null);' in TSX  # fixed window slid as file grew; effect above [menuId] dep
