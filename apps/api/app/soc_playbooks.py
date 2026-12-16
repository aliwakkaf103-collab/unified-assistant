"""M10 slice 1: written incident playbooks for the incident types classify_event_mitre produces.

Read-only: GET /api/v1/soc/playbooks (soc:read). Playbooks describe what a human does; no step runs
automatically, and every containment action still needs an approved response (execute_soc_response).
"""
from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, Request

from app.deps import require_perm
from app.envelope import ok_response
from domain import TenantContext

PLAYBOOKS: list[dict[str, Any]] = [
    {
        "id": "credential-brute-force",
        "title": "Repeated failed sign-ins (brute force)",
        "technique": "T1110 Brute Force",
        "severity": "high",
        "triage": ["Count failed sign-ins per account and per source in the last hour.", "Check whether any later sign-in for the same account succeeded."],
        "contain": ["Propose a response to lock the targeted account or require a password reset (needs approval)."],
        "recover": ["Reset the password through the reset email flow.", "Review active sessions and revoke unknown ones."],
        "evidence": ["security_events rows", "audit_events for auth.failed and auth.session"],
    },
    {
        "id": "privilege-change",
        "title": "Unexpected role or admin change",
        "technique": "T1078 Valid Accounts",
        "severity": "high",
        "triage": ["Find who changed the role and from which session.", "Compare with the invite or approval that should explain it."],
        "contain": ["Propose a response to revert the role and revoke that session (needs approval)."],
        "recover": ["Rotate the credentials of the affected users.", "Record the cause in the incident timeline."],
        "evidence": ["audit_events for role changes", "security_events rows"],
    },
    {
        "id": "data-exfiltration",
        "title": "Unauthorized outbound data (exfiltration)",
        "technique": "T1567 Exfiltration Over Web Service",
        "severity": "critical",
        "triage": ["Identify the destination and the task or skill that sent it.", "Check egress allowlists and the approval trail for that tool."],
        "contain": ["Propose a response to disable the skill or integration involved (needs approval).", "Switch on maintenance mode if the cause is unclear."],
        "recover": ["Rotate any secret the destination could have seen.", "Tell the owner what data left, using the audit trail."],
        "evidence": ["security_events rows", "skill_runs and tool call logs", "approval_requests"],
    },
    {
        "id": "token-reuse",
        "title": "Reused or stolen access token",
        "technique": "T1528 Steal Application Access Token",
        "severity": "critical",
        "triage": ["Find the token's first and later uses and their sources.", "Check whether the owner was signed in from both places."],
        "contain": ["Propose a response to revoke the token or device (needs approval)."],
        "recover": ["Issue a new token and pair the device again.", "Review other tokens created in the same window."],
        "evidence": ["security_events rows", "oauth token rotation records", "device pairing records"],
    },
    {
        "id": "scan-observed",
        "title": "Scanning or reconnaissance observed",
        "technique": "T1595 Active Scanning (Observed)",
        "severity": "low",
        "triage": ["Check whether the source repeats or targets many routes."],
        "contain": ["Usually none; rate limits already apply. Raise only if it escalates."],
        "recover": ["Note the pattern in the weekly security digest."],
        "evidence": ["security_events rows"],
    },
]


def playbook_route(request: Request, ctx: TenantContext = Depends(require_perm("soc:read"))):
    return ok_response(request, {"items": PLAYBOOKS, "note": "Playbooks guide a human. Nothing here runs automatically."})


def register_soc_playbooks(app: FastAPI) -> None:
    app.get("/api/v1/soc/playbooks", summary="List incident playbooks (read-only)", tags=["SOC"])(playbook_route)
