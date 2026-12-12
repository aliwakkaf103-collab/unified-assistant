from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_tools_and_approvals_localized():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert '"side-effect"' not in s and '"read-only"' not in s
    assert "String(a.risk_level)}</Badge> <Badge>{String(a.status)}" not in s
    assert "RISK_KEYS" in s and "APPROVAL_STATUS_KEYS" in s
    t = (SRC / "i18n/translations.ts").read_text()
    for k in ("toolSideEffect", "riskHigh", "approvalStatusPending"):
        assert t.count(k + ":") == 2
