from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_time_invites():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert "String(inv.created_at)" not in s and "formatDateTime(inv.created_at, lang)" in s
