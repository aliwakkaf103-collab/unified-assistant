from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_curation_decision_badge_localized():
    """The auto-curation badge showed the raw English decision."""
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert "MEMORY_DECISION_KEYS" in s
    assert "{String(cur.decision)}</Badge>" not in s
    tr = (SRC / "i18n/translations.ts").read_text()
    for key in ["memoryDecisionPromote", "memoryDecisionReview", "memoryDecisionReject"]:
        assert tr.count(key + ":") == 2, key
