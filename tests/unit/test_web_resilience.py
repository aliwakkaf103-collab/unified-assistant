from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def _r(p):
    return (SRC / p).read_text(encoding="utf-8")


def test_document_title_per_screen():
    s = _r("App.tsx")
    assert "document.title" in s and "documentTitleFor" in s
    assert "screenTitleKeyFor" in _r("screenTitle.ts")


def test_theme_color_follows_theme():
    s = _r("i18n/I18nContext.tsx")
    assert "theme-color" in s and "#0d1117" in s and "#1e3a5f" in s


def test_offline_banner_and_refresh():
    assert "offlineBanner" in _r("App.tsx")
    t = _r("i18n/translations.ts")
    assert t.count("offlineBanner") >= 2


def test_reduced_motion_block():
    assert "prefers-reduced-motion" in _r("styles/global.css")


def test_enter_key_hint():
    c = _r("screens/ConversationsScreen.tsx")
    assert 'enterKeyHint="send"' in c
