from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_invite_max_uses_clamped_to_documented_range():
    """The input declared min=1 max=100 but only clamped the low end, so a
    typed 500 went straight to POST /admin/invites."""
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert "Math.min(100, Math.max(1, Number(e.target.value) || 1))" in s
