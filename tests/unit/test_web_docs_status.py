from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_documents_list_has_empty_state_and_localized_status():
    s = ((SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text() + (SRC / "screens/KnowledgeScreen.tsx").read_text())
    assert "DOC_STATUS_KEYS" in s and 'documents.length === 0' in s and 'emptyDocuments' in s
    assert "{String(d.status)} (" not in s
    t = (SRC / "i18n/translations.ts").read_text()
    assert t.count("docStatusIndexed:") == 2 and t.count("emptyDocuments:") == 2
