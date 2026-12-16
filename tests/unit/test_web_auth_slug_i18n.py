from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_slug_error_uses_translation_key_not_inline_bilingual_string():
    s = (SRC / "screens/AuthScreen.tsx").read_text()
    assert 'setError(t("authSlugInvalid"))' in s
    assert "معرّف مساحة العمل" not in s


def test_slug_invalid_key_in_both_languages():
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("authSlugInvalid:") == 2
