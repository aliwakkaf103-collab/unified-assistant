from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_memory_row_wraps_and_inputs_are_labelled():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert "flexShrink: 0 }}>\n            {m.status" not in s
    assert 'minWidth: 0, overflowWrap: "anywhere"' in s
    for k in ("memorySearchPlaceholder", "memorySubjectPlaceholder", "memoryContentPlaceholder"):
        assert f'aria-label={{t("{k}")}}' in s
