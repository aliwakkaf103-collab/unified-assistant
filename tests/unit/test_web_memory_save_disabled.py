from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_memory_save_disabled_until_required_fields_filled():
    """Saving a memory with an empty subject or content silently no-oped."""
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert "disabled={!projectId || !subject.trim() || !content.trim()}" in s
