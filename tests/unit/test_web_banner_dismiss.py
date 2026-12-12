"""Track (bo): the conversation error banner is dismissible."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI = (ROOT / "apps/web/src/components/ui.tsx").read_text(encoding="utf-8")
CONV = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text(encoding="utf-8")
T = (ROOT / "apps/web/src/i18n/translations.ts").read_text(encoding="utf-8")


def test_banner_supports_optional_dismiss():
    assert "onDismiss?: () => void;" in UI
    assert "dismissLabel?: string;" in UI
    assert 'className="banner-dismiss"' in UI
    assert "aria-label={dismissLabel" in UI


def test_conversation_error_banner_passes_dismiss():
    assert 'onDismiss={() => setError(null)}' in CONV
    assert 'dismissLabel={t("dismissBanner")}' in CONV


def test_dismiss_key_in_both_locales():
    assert T.count("dismissBanner:") == 2
