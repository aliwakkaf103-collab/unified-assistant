"""C10: subscriber data export structure tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_export_panel_downloads_client_side_bundle():
    panel = (WEB / "subscriber" / "SubscriberDataExport.tsx").read_text()
    assert "Blob" in panel
    assert "a30-export-" in panel
    # Only reads endpoints the subscriber can already read; no mutations.
    for verb in ('method: "POST"', 'method: "PUT"', 'method: "PATCH"', 'method: "DELETE"'):
        assert verb not in panel, verb
    for path in ('"/me"', "/tasks", "/memory/search", "/documents", "/integrations", "/notifications", "/usage", "/budgets"):
        assert path in panel, path


def test_lane_c_registry_mounts_export_panel():
    registry = (WEB / "subscriber" / "index.tsx").read_text()
    assert "<SubscriberDataExport />" in registry
    assert "CollapsibleSection" in registry


def test_translations_cover_export_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in (
        "subExportTitle",
        "subExportExplainer",
        "subExportButton",
        "subExportRunning",
        "subExportDone",
        "subExportHonestScope",
        "subExportSection_profile",
        "subExportSection_tasks",
        "subExportSection_memory",
        "subExportSection_documents",
        "subExportSection_integrations",
        "subExportSection_notifications",
        "subExportSection_usage",
        "subExportSection_budget",
    ):
        assert translations.count(f"{key}:") == 2, key
