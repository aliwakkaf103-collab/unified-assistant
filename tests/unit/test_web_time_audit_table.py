from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_time_audit_table():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert "String(a.occurred_at)" not in s and "formatDateTime(a.occurred_at, lang)" in s
