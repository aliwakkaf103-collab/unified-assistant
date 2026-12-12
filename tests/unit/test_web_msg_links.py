"""Track (bk): bare URLs in message bubbles render as safe links."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text(encoding="utf-8")
CSS = (ROOT / "apps/web/src/styles/global.css").read_text(encoding="utf-8")


def test_linkified_component_used_in_bubbles():
    assert "function Linkified({ text }: { text: string })" in TSX
    assert "<Linkified text={String(m.content)} />" in TSX


def test_links_open_safely_in_a_new_tab():
    assert 'target="_blank"' in TSX
    assert 'rel="noopener noreferrer"' in TSX
    assert 'className="msg-link"' in TSX
    assert 'dir="ltr"' in TSX  # URLs keep digit/letter order inside RTL text


def test_trailing_punctuation_excluded():
    # http(s) only, and Arabic/Latin sentence punctuation is trimmed off the match.
    assert "https?:\\/\\/" in TSX
    assert "URL_TRAIL" in TSX
    assert "،؛؟" in TSX


def test_msg_link_style():
    assert ".msg-link" in CSS
