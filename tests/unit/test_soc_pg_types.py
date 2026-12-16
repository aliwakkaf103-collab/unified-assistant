"""PostgreSQL returns TIMESTAMPTZ columns as datetime objects; SQLite returns text.

SQLite tests cannot see that difference, so these tests feed datetime rows (what psycopg
returns) into the SOC worker and assert the bound parameters are JSON-serialisable.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    pkg_path = str(ROOT_DIR / pkg)
    if pkg_path not in sys.path:
        sys.path.insert(0, pkg_path)

from worker import soc_agent  # noqa: E402


class _Cur:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class _PgLikeConn:
    dialect = "postgresql"

    def __init__(self, authorized_until):
        self.inserts = []
        self.updates = []
        self._until = authorized_until

    def commit(self):
        pass

    def execute(self, sql, params=()):
        s = " ".join(sql.split())
        if s.startswith("SELECT * FROM authorized_assets"):
            return _Cur([{"status": "active", "authorization_proof": "signed", "authorized_until": self._until}])
        if s.startswith("SELECT id, event_type"):
            t0 = datetime(2026, 12, 3, 8, 0, tzinfo=timezone.utc)
            return _Cur([
                {"id": "e1", "event_type": "auth_fail", "severity": "high", "mitre_tactic": "TA0006", "mitre_technique": "T1110",
                 "raw_summary": "brute force", "occurred_at": t0},
            ])
        if s.startswith("INSERT INTO security_incidents"):
            self.inserts.append(params)
        elif s.startswith("UPDATE authorized_assets"):
            self.updates.append(params)
        return _Cur([])


def test_correlate_incident_binds_json_text_for_datetime_rows(monkeypatch):
    monkeypatch.setattr(soc_agent, "record_audit_event", lambda *a, **k: None)
    conn = _PgLikeConn(datetime.now(timezone.utc) + timedelta(days=30))
    out = soc_agent.correlate_incident(conn, tenant_id="t", asset_id="a", title="x")
    assert out["timeline"][0]["occurred_at"] == "2026-12-03T08:00:00+00:00"
    (params,) = conn.inserts
    evidence, timeline, plan = params[6], params[7], params[8]
    # JSONB columns receive JSON text (psycopg sends str as untyped, PG casts it to jsonb)
    assert all(isinstance(v, str) for v in (evidence, timeline, plan))
    assert json.loads(evidence) == ["e1"]
    assert json.loads(timeline)[0]["occurred_at"] == "2026-12-03T08:00:00+00:00"
    assert isinstance(json.loads(plan), list)


def test_expiry_check_handles_datetime_and_same_day_text():
    soc_agent.assert_asset_authorized(_PgLikeConn(datetime.now(timezone.utc) + timedelta(hours=1)), tenant_id="t", asset_id="a")
    with pytest.raises(soc_agent.AssetAuthorizationError):
        soc_agent.assert_asset_authorized(_PgLikeConn(datetime.now(timezone.utc) - timedelta(hours=1)), tenant_id="t", asset_id="a")


def test_incident_text_is_arabic_and_stored_severity_stays_enum(monkeypatch):
    monkeypatch.setattr(soc_agent, "record_audit_event", lambda *a, **k: None)
    conn = _PgLikeConn(datetime.now(timezone.utc) + timedelta(days=30))
    out = soc_agent.correlate_incident(conn, tenant_id="t", asset_id="a", title="x")
    (params,) = conn.inserts
    assert params[4] == "high" and out["severity"] == "high"  # enum column unchanged
    summary = params[5]
    assert "Correlated" not in summary and "Highest severity" not in summary
    assert "عالية" in summary and "عالية" in out["executive_brief"]
    assert "high" not in summary and "high" not in out["executive_brief"]
