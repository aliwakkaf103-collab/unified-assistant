from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_memory_filter_has_no_match_state():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert "visibleMemories.length === 0" in s and 'memoryNoMatch' in s
    t = (SRC / "i18n/translations.ts").read_text()
    assert t.count("memoryNoMatch:") == 2
