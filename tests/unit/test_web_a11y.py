import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def _lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _ratio(a, b):
    hi, lo = sorted([_lum(a), _lum(b)], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _token(block_start, name):
    s = (SRC / "styles/tokens.css").read_text()
    seg = s[s.index(block_start):]
    return re.search(name + r":\s*(#[0-9a-fA-F]{6})", seg).group(1)


def test_muted_text_contrast_aa_day_and_night():
    assert _ratio(_token('[data-theme="day"]', "--text-muted"), _token('[data-theme="day"]', "--surface")) >= 4.5
    assert _ratio(_token('[data-theme="day"]', "--text-muted"), _token('[data-theme="day"]', "--bg")) >= 4.5
    assert _ratio(_token('[data-theme="night"]', "--text-muted"), _token('[data-theme="night"]', "--surface")) >= 4.5


def test_tab_bar_labelled_and_marks_current():
    s = (SRC / "components/chrome.tsx").read_text()
    assert 'aria-label="Tabs"' not in s and 'aria-label={t("tabsAria")}' in s
    assert 'aria-current' in s
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("tabsAria:") == 2


def test_touch_targets_44px_for_voice_buttons():
    css = (SRC / "styles/global.css").read_text()
    blk = css[css.index(".voice-mic-btn,"):css.index("@keyframes voice-pulse")]
    assert "min-width: 40px" not in blk and "height: 32px" not in blk


def test_composer_inputs_have_accessible_names():
    c = (SRC / "screens/ConversationsScreen.tsx").read_text()
    assert 'aria-label={t("messagePlaceholder")}' in c
    k = (SRC / "screens/CoreScreens.tsx").read_text()
    assert 'aria-label={t("promptPlaceholder")}' in k and 'aria-label={t("manualTaskPlaceholder")}' in k
