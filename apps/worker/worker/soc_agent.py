from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from app.db import DBConnection
from app.helpers import is_past, parse_json_field, record_audit_event, utc_now

INCIDENT_STATES = ("detected", "triaged", "investigating", "contained", "resolved", "closed")


class AssetAuthorizationError(PermissionError):
    pass


def assert_asset_authorized(conn: DBConnection, *, tenant_id: str, asset_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM authorized_assets WHERE id = ? AND tenant_id = ?",
        (asset_id, tenant_id),
    ).fetchone()
    if not row:
        raise AssetAuthorizationError("Asset is not registered in authorized scope")
    if row["status"] != "active":
        raise AssetAuthorizationError(f"Asset monitoring is {row['status']}")
    if not str(row["authorization_proof"]).strip():
        raise AssetAuthorizationError("Asset lacks documented authorization proof")
    now = utc_now()
    if is_past(row["authorized_until"]):
        conn.execute(
            "UPDATE authorized_assets SET status = 'expired', updated_at = ? WHERE id = ? AND tenant_id = ?",
            (now, asset_id, tenant_id),
        )
        conn.commit()
        raise AssetAuthorizationError("Asset authorization has expired; monitoring stopped automatically")
    return dict(row)


def classify_event_mitre(event_type: str, raw_summary: str) -> tuple[str, str, str]:
    txt = f"{event_type} {raw_summary}".lower()
    if "auth_fail" in txt or "brute" in txt or "invalid credentials" in txt:
        return "high", "TA0006 Credential Access", "T1110 Brute Force"
    if "privilege" in txt or "role_change" in txt or "admin" in txt:
        return "high", "TA0004 Privilege Escalation", "T1078 Valid Accounts"
    if "exfil" in txt or "unauthorized_egress" in txt:
        return "critical", "TA0010 Exfiltration", "T1567 Exfiltration Over Web Service"
    if "token_reuse" in txt:
        return "critical", "TA0006 Credential Access", "T1528 Steal Application Access Token"
    return "low", "TA0043 Reconnaissance", "T1595 Active Scanning (Observed)"


def ingest_security_event(
    conn: DBConnection,
    *,
    tenant_id: str,
    asset_id: str,
    source: str,
    event_type: str,
    raw_summary: str,
    occurred_at: str | None = None,
    user_id: str | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    assert_asset_authorized(conn, tenant_id=tenant_id, asset_id=asset_id)
    severity, tactic, technique = classify_event_mitre(event_type, raw_summary)
    ev_id = str(uuid4())
    now = utc_now()
    occ = occurred_at or now
    normalized = {
        "event_type": event_type,
        "severity": severity,
        "mitre": {"tactic": tactic, "technique": technique},
        "source": source,
    }
    conn.execute(
        """
        INSERT INTO security_events
            (id, tenant_id, asset_id, user_id, session_id, source, event_type, severity, mitre_tactic, mitre_technique, raw_summary, normalized_json, occurred_at, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (ev_id, tenant_id, asset_id, user_id, session_id, source, event_type, severity, tactic, technique, raw_summary, json.dumps(normalized), occ, now),
    )
    return {"id": ev_id, "severity": severity, "mitre_tactic": tactic, "mitre_technique": technique, "occurred_at": occ}


# Display words only. The stored severity column keeps the English enum (low/medium/high/critical).
SEVERITY_AR = {"low": "منخفضة", "medium": "متوسطة", "high": "عالية", "critical": "حرجة"}


def correlate_incident(
    conn: DBConnection,
    *,
    tenant_id: str,
    asset_id: str,
    title: str,
) -> dict[str, Any]:
    assert_asset_authorized(conn, tenant_id=tenant_id, asset_id=asset_id)
    # Newest 50 (an incident must reflect current activity, not the oldest events), shown oldest-first.
    events = [
        dict(r)
        for r in conn.execute(
            """
            SELECT id, event_type, severity, mitre_tactic, mitre_technique, raw_summary, occurred_at
            FROM security_events
            WHERE tenant_id = ? AND asset_id = ?
            ORDER BY occurred_at DESC LIMIT 50
            """,
            (tenant_id, asset_id),
        ).fetchall()
    ]
    events.reverse()
    if not events:
        raise ValueError("No verified security events found to build an evidence-backed incident")

    sev_rank = {"low": 1, "medium": 2, "high": 3, "critical": 4}
    max_sev = max(events, key=lambda e: sev_rank.get(str(e["severity"]), 1))["severity"]
    evidence_ids = [str(e["id"]) for e in events]
    timeline = [
        {
            # PostgreSQL returns TIMESTAMPTZ as datetime (SQLite returns text); json.dumps cannot take it.
            "occurred_at": e["occurred_at"].isoformat() if hasattr(e["occurred_at"], "isoformat") else e["occurred_at"],
            "event_id": str(e["id"]),
            "event_type": e["event_type"],
            "mitre": f"{e['mitre_tactic']} / {e['mitre_technique']}",
            "summary": e["raw_summary"],
        }
        for e in events
    ]
    response_plan = [
        {"priority": 1, "action": "preserve_evidence", "requires_approval": False, "note": "حفظ السجلات والأدلة أولاً قبل أي تغيير"},
        {"priority": 2, "action": "revoke_sessions", "requires_approval": True, "note": "إبطال الجلسات المشبوهة بعد موافقة المسؤول"},
        {"priority": 3, "action": "rotate_secret", "requires_approval": True, "note": "تدوير المفاتيح المتأثرة بعد الموافقة"},
    ]
    sev_ar = SEVERITY_AR.get(str(max_sev), str(max_sev))
    summary = f"تم ربط {len(events)} حدثاً موثقاً على الأصل {asset_id}. أعلى درجة خطورة: {sev_ar}."
    exec_brief = f"تم رصد حادث أمني ({title}) بدرجة خطورة {sev_ar} استناداً إلى {len(events)} حدثاً موثقاً، وتوصي الخطة بحفظ الأدلة أولاً ثم إبطال الجلسات بعد الموافقة."

    inc_id = str(uuid4())
    now = utc_now()
    conn.execute(
        """
        INSERT INTO security_incidents
            (id, tenant_id, asset_id, title, severity, status, summary, evidence_event_ids, timeline_json, response_plan_json, executive_brief, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, 'triaged', ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            inc_id,
            tenant_id,
            asset_id,
            title,
            max_sev,
            summary,
            json.dumps(evidence_ids),
            json.dumps(timeline, ensure_ascii=False, default=str),
            json.dumps(response_plan, ensure_ascii=False),
            exec_brief,
            now,
            now,
        ),
    )
    record_audit_event(
        conn,
        tenant_id=tenant_id,
        actor_type="agent",
        actor_id=None,
        action="soc.incident_correlated",
        resource_type="security_incident",
        resource_id=inc_id,
        outcome="success",
        metadata={"evidence_count": len(evidence_ids), "severity": max_sev},
    )
    return {
        "id": inc_id,
        "status": "triaged",
        "severity": max_sev,
        "evidence_event_ids": evidence_ids,
        "timeline": timeline,
        "response_plan": response_plan,
        "executive_brief": exec_brief,
    }
