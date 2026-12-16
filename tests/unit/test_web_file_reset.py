from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_document_picker_resets_so_same_file_can_be_repicked():
    s = ((SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text() + (SRC / "screens/KnowledgeScreen.tsx").read_text())
    i = s.index("async function handleFileUpload")
    seg = s[i:i + 500]
    assert 'input.value = ""' in seg and seg.index('input.value = ""') < seg.index("await uploadFile(file)")
