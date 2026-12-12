"""Track (bp): in-chat search match count is announced to screen readers."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text(encoding="utf-8")
T = (ROOT / "apps/web/src/i18n/translations.ts").read_text(encoding="utf-8")


def test_count_is_a_status_region():
    block = TSX.split('className="conv-chat-search-count"', 1)[1].split("</span>\n", 1)[0]
    assert 'role="status"' in block  # implicit aria-live=polite


def test_count_has_screen_reader_label():
    # A bare digit announces as a number; the sr-only suffix makes it "N search matches".
    block = TSX.split('className="conv-chat-search-count"', 1)[1].split("</span>\n", 1)[0]
    assert 'className="sr-only"' in block
    assert 't("searchMatches")' in block


def test_matches_key_in_both_locales():
    assert T.count("searchMatches:") == 2
