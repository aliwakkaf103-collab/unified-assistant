"""Track (ac): download transcript as a .txt file."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_download_wiring_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "function downloadTranscript()" in tsx
    assert "buildTranscriptText" in tsx
    assert 't("downloadTranscript")' in tsx


def test_download_uses_blob_and_bom():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "new Blob([" in tsx
    assert "\\uFEFF" in tsx
    assert 'a.download = ' in tsx
    assert "URL.revokeObjectURL" in tsx


def test_filename_sanitized():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert 'replace(/[\\\\/:*?"<>|]/g, "_")' in tsx


def test_i18n_key_present():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    assert t.count("downloadTranscript:") == 2, "downloadTranscript must exist in both ar and en blocks"
