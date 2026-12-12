from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_approval_decision_surfaces_errors():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    i = s.index("`/approvals/${pendingAction.id}/decision`")
    seg = s[i - 200:i + 500]
    assert "try {" in seg and "setDecisionError(friendlyError(err))" in seg and "finally" in seg
    assert "decisionError &&" in s
