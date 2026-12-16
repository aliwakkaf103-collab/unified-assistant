from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_memory_and_document_delete_surface_errors():
    s = ((SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text() + (SRC / "screens/KnowledgeScreen.tsx").read_text())
    for call in ("`/memory/items/${deleteId}`", "`/documents/${deleteDocId}`"):
        i = s.index(call)
        seg = s[i - 120:i + 400]
        assert "try {" in seg and "friendlyError(err)" in seg and "finally" in seg
