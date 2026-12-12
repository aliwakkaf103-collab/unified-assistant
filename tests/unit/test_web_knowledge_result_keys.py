from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_search_results_use_stable_keys_not_array_index():
    """key={idx} remounts result cards whenever results reorder."""
    s = ((SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text() + (SRC / "screens/KnowledgeScreen.tsx").read_text())
    assert "key={idx}" not in s
    assert "r.document_id ?? r.id ?? r.filename" in s
