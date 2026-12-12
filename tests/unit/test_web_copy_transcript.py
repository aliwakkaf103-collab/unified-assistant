"""Track (u): copy whole transcript button structure tests."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_copy_transcript_handler_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "async function copyTranscript()" in tsx
    assert "transcriptCopied" in tsx
    assert 't("copyTranscript")' in tsx


def test_transcript_format_uses_sender_labels():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert 't("senderYou")' in tsx
    assert 't("senderA30")' in tsx
    assert 'm.sender_type === "user"' in tsx


def test_i18n_key_present():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    assert t.count("copyTranscript:") == 2, "copyTranscript must exist in both ar and en blocks"


def test_transcript_includes_attachment_filenames():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "messages.flatMap" in tsx
    assert "a.filename" in tsx
    assert "📎" in tsx


def test_transcript_lines_include_bubble_time():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "[${bubbleTime(m.created_at, lang)}]" in tsx
