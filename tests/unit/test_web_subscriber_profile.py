"""C09: subscriber profile + language settings structure tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_profile_panel_fetches_me_and_switches_language():
    panel = (WEB / "subscriber" / "SubscriberProfileSettings.tsx").read_text()
    assert '"/me"' in panel
    assert "setLang" in panel
    assert "memberships" in panel


def test_lane_c_registry_mounts_profile_panel():
    registry = (WEB / "subscriber" / "index.tsx").read_text()
    assert "<SubscriberProfileSettings />" in registry
    assert "CollapsibleSection" in registry


def test_translations_cover_profile_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in ("subProfileTitle", "subProfileMfaOn", "subProfileMfaOff", "subProfileJoined", "subProfileLanguage"):
        assert translations.count(f"{key}:") == 2, key
