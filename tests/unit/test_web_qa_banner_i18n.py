from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_qa_banner_uses_translation_key():
    """The QA-preview banner was hardcoded English in every language."""
    s = (SRC / "App.tsx").read_text()
    assert 't("qaPreviewBanner")' in s
    assert "local to this tab" not in s
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("qaPreviewBanner:") == 2
