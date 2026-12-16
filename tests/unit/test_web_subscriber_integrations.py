"""C05: subscriber integrations page structure tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_integrations_page_lists_and_revokes():
    panel = (WEB / "subscriber" / "SubscriberIntegrationsPage.tsx").read_text()
    assert '"/integrations"' in panel
    assert "/revoke" in panel
    assert 'method: "POST"' in panel


def test_lane_c_registry_mounts_integrations_page():
    registry = (WEB / "subscriber" / "index.tsx").read_text()
    assert "<SubscriberIntegrationsPage />" in registry
    assert "CollapsibleSection" in registry


def test_translations_cover_integrations_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in (
        "subIntegrationsTitle",
        "subIntegrationsEmpty",
        "subIntegrationsColProvider",
        "subIntegrationsColName",
        "subIntegrationsColScopes",
        "subIntegrationsColStatus",
        "subIntegrationsColActions",
        "subIntegrationsDisconnect",
        "subIntegrationsRevoked",
    ):
        assert translations.count(f"{key}:") == 2, key
