from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_time_emaillog():
    s = (SRC / "admin/security/EmailLogPanel.tsx").read_text()
    assert "<td>{m.created_at}</td>" not in s and "formatDateTime(m.created_at, lang)" in s
