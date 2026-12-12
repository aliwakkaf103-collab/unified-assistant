from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_monthly_limit_accepts_decimals_like_daily():
    """The monthly input used step=1 while the daily one and the parser both
    accept decimals; a limit like 250.5 failed native validation."""
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    monthly = s[s.index("max={1000000}"):]
    monthly = monthly[:monthly.index("onChange")]
    assert 'step="0.1"' in monthly
