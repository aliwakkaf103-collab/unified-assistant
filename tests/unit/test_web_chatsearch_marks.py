"""Track (bi): in-conversation search highlights matches inside bubbles."""
from pathlib import Path

TSX = (Path(__file__).resolve().parents[2] / "apps" / "web" / "src" / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")


def test_find_marks_helper_case_insensitive_and_capped():
    helper = (Path(__file__).resolve().parents[2] / "apps" / "web" / "src" / "screens" / "searchMarks.ts").read_text(encoding="utf-8")
    assert 'import { findMarks } from "./searchMarks";' in TSX
    assert "export function findMarks(text: string, query: string): number[][]" in helper
    assert "norm.indexOf(needle)" in helper  # case/diacritic-folded scan
    assert "marks.length < 100" in helper  # pathological long messages stay cheap


def test_bubbles_highlight_when_chat_search_active():
    assert "<Highlighted text={String(m.content)} marks={findMarks(String(m.content), chatQueryTrim)} />" in TSX
    # Linkified rendering kept when the chat search is closed (track bk).
    assert "<Linkified text={String(m.content)} />" in TSX


def test_marks_use_existing_conv_mark_style():
    assert 'className="conv-mark"' in TSX
