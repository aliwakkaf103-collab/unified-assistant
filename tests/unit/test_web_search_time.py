"""Track (bn): search-hit rows show the conversation's relative time, like list rows."""
from pathlib import Path

TSX = (Path(__file__).resolve().parents[2] / "apps" / "web" / "src" / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")


def test_search_hit_rows_show_relative_time():
    hit_block = TSX.split("(hits || []).map((h, hi) => {", 1)[1].split("})", 1)[0]
    assert 'className="conv-time"' in hit_block
    assert "relativeTime(hitConv.last_message_at || hitConv.created_at, t, lang)" in hit_block


def test_time_comes_from_the_loaded_conversation():
    # Same source as be's badges: the already-loaded conversation, no new fetch.
    assert "conversations.find((c) => String(c.id) === h.conversation_id)" in TSX
