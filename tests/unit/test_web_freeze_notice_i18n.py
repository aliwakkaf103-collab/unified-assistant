from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_freeze_notice_text_lives_in_translations():
    """The freeze banner hardcoded both languages inline in App.tsx."""
    s = (SRC / "App.tsx").read_text()
    assert 't("freezeNotice")' in s
    assert "المنصة مغلقة مؤقتاً" not in s
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("freezeNotice:") == 2
