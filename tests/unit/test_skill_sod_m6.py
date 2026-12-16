"""M6: optional separation-of-duties gate on skill publish."""
from pathlib import Path


def test_sod_gate_present():
    src = (Path(__file__).resolve().parents[2] / "apps/api/app/skills_api.py").read_text()
    assert "A30_REQUIRE_SEPARATE_APPROVER" in src and 'row["created_by"] == ctx.user_id' in src
