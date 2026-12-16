from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_time_audit_explorer():
    s = (SRC / "admin/security/AuditExplorerPanel.tsx").read_text()
    assert "<td>{e.occurred_at}</td>" not in s and "formatDateTime(e.occurred_at, lang)" in s
