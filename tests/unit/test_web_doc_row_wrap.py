from pathlib import Path

_SD = Path(__file__).resolve().parents[2] / "apps/web/src/screens"
SRC = (_SD / "KnowledgeAndGovernanceScreens.tsx").read_text(encoding="utf-8") + (_SD / "KnowledgeScreen.tsx").read_text(encoding="utf-8")


def test_document_row_wraps_long_filenames_and_keeps_delete_reachable():
    row = SRC.split("documents.map((d) => (", 1)[1].split("<Badge>", 1)[0]
    assert "flexWrap: \"wrap\"" in row
    assert "overflowWrap: \"anywhere\"" in row and "minWidth: 0" in row
