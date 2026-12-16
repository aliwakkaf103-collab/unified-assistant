from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_register_success_shows_confirmation_not_login_title():
    """A successful signup showed the 'Sign In' title as the success banner."""
    s = (SRC / "screens/AuthScreen.tsx").read_text()
    assert 'setSuccess(t("authRegisterDone"))' in s
    assert 'setSuccess(t("authLoginTitle"))' not in s


def test_register_done_key_in_both_languages():
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("authRegisterDone:") == 2
