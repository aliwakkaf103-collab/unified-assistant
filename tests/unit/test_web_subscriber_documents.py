"""C04: subscriber documents list structure tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_documents_list_exists_and_fetches_documents():
    panel = (WEB / "subscriber" / "SubscriberDocumentsList.tsx").read_text()
    assert "/documents" in panel
    assert "apiFetch" in panel
    # Registering/uploading/deleting documents belongs to other lanes. The only write here is P22 tagging (PUT /documents/{id}/tags).
    for verb in ('method: "POST"', 'method: "PATCH"', 'method: "DELETE"'):
        assert verb not in panel, verb
    assert panel.count('method: "PUT"') == 1 and "/tags" in panel


def test_lane_c_registry_mounts_documents_list():
    registry = (WEB / "subscriber" / "index.tsx").read_text()
    assert "<SubscriberDocumentsList />" in registry
    assert "CollapsibleSection" in registry


def test_translations_cover_documents_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in ("subDocsTitle", "subDocsEmpty", "subDocsColName", "subDocsColType", "subDocsColSize", "subDocsColStatus", "subDocsColUploaded"):
        assert translations.count(f"{key}:") == 2, key
