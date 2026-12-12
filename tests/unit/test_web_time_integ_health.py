from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_time_integ_health():
    s = (SRC / "admin/security/IntegrationHealthPanel.tsx").read_text()
    assert "a.created_at.slice(0, 10)" not in s and "<td>{i.updated_at}</td>" not in s
    assert "formatDateTime(i.updated_at, lang)" in s and "formatDate(a.created_at, lang)" in s
