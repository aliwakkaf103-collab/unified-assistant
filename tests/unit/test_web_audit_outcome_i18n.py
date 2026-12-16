from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_audit_outcome_badge_localized():
    """The audit log showed raw English outcomes in the Arabic UI."""
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert "AUDIT_OUTCOME_KEYS" in s
    assert "<Badge>{String(a.outcome)}</Badge>" not in s
    tr = (SRC / "i18n/translations.ts").read_text()
    for key in ["outcomeSuccess", "outcomeFailure", "outcomeDenied"]:
        assert tr.count(key + ":") == 2, key
