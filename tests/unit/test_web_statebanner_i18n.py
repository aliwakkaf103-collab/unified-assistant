from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_statebanner_fallback_labels_are_localized():
    """Retry/Dismiss fallbacks must come from translations, not hardcoded English."""
    s = (SRC / "components/ui.tsx").read_text()
    assert '"Retry"' not in s
    assert '"Dismiss"' not in s
    assert 'retryLabel || t("retry")' in s
    assert 'dismissLabel || t("dismissBanner")' in s


def test_fallback_keys_exist_in_both_languages():
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("retry:") >= 2
    assert tr.count("dismissBanner:") == 2
