"""M11 slice 2: POST /api/v1/opportunities/score, an advisory scoring sheet. Computes only; stores nothing.

Criteria come from BUSINESS_AND_RESOURCE_GOVERNANCE.md section "Opportunity scoring": demand, feasibility,
differentiation, risk, cost, expected effort. Risk, cost and effort count against the score (a low value is good).
Each score is 0 to 5. Every number ships with its basis: which criteria had a written note, and a confidence
label. The result is labelled advisory and cannot start any action.
"""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field

from app.db import db_session
from app.deps import ApiError, require_perm
from app.helpers import utc_now

from app.envelope import ok_response
from domain import TenantContext

CRITERIA = {
    "demand": ("up", 3.0),
    "feasibility": ("up", 2.0),
    "differentiation": ("up", 2.0),
    "risk": ("down", 2.0),
    "cost": ("down", 1.5),
    "effort": ("down", 1.5),
}
MAX_SCORE = 5.0


class CriterionIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    score: float = Field(ge=0.0, le=MAX_SCORE)
    note: str = Field(default="", max_length=500)


class OpportunityIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    criteria: list[CriterionIn] = Field(min_length=1, max_length=len(CRITERIA))
    assumptions: list[str] = Field(default_factory=list, max_length=20)


def score_opportunity(title: str, criteria: list[dict[str, Any]], assumptions: list[str]) -> dict[str, Any]:
    seen: dict[str, dict[str, Any]] = {}
    unknown: list[str] = []
    for c in criteria:
        name = str(c["name"]).strip().lower()
        if name not in CRITERIA:
            unknown.append(name)
        elif name not in seen:
            seen[name] = c
    rows = []
    weighted = 0.0
    total_weight = 0.0
    for name, c in seen.items():
        direction, weight = CRITERIA[name]
        value = float(c["score"])
        goodness = value if direction == "up" else MAX_SCORE - value
        weighted += goodness * weight
        total_weight += weight
        rows.append({"name": name, "score": value, "direction": direction, "weight": weight, "note": c.get("note", "")})
    total = round(weighted / total_weight / MAX_SCORE * 100, 1) if total_weight else 0.0
    missing = sorted(set(CRITERIA) - set(seen))
    with_notes = sum(1 for r in rows if r["note"].strip())
    if len(rows) == len(CRITERIA) and with_notes == len(CRITERIA) and assumptions:
        confidence = "medium"
    else:
        confidence = "low"
    return {
        "title": title,
        "total": total,
        "scale": "0-100, higher is better",
        "criteria": rows,
        "basis": {
            "criteria_scored": len(rows),
            "criteria_expected": len(CRITERIA),
            "criteria_with_notes": with_notes,
            "missing": missing,
            "unknown_ignored": sorted(set(unknown)),
            "assumptions": assumptions,
            "confidence": confidence,
            "note": "Scores are the caller's own estimates. This sheet does not measure anything.",
        },
        "status": "advisory",
    }


def score_route(request: Request, body: OpportunityIn, ctx: TenantContext = Depends(require_perm("usage:read"))):
    return ok_response(request, score_opportunity(body.title, [c.model_dump() for c in body.criteria], body.assumptions))


def save_route(request: Request, body: OpportunityIn, ctx: TenantContext = Depends(require_perm("task:write"))):
    """Score and keep the sheet. The stored copy is the advisory result as returned; nothing else runs."""
    result = score_opportunity(body.title, [c.model_dump() for c in body.criteria], body.assumptions)
    sid = str(uuid4())
    with db_session(tenant_id=ctx.tenant_id) as conn:
        conn.execute(
            "INSERT INTO opportunity_sheets (id, tenant_id, user_id, title, total, result_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sid, ctx.tenant_id, ctx.user_id, body.title, float(result["total"]), json.dumps(result, ensure_ascii=False), utc_now()),
        )
    return ok_response(request, {"id": sid, **result}, status_code=201)


def list_route(request: Request, ctx: TenantContext = Depends(require_perm("usage:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = conn.execute(
            "SELECT id, title, total, created_at FROM opportunity_sheets WHERE tenant_id = ? ORDER BY created_at DESC LIMIT 100", (ctx.tenant_id,)
        ).fetchall()
    return ok_response(request, {"items": [{"id": str(r["id"]), "title": r["title"], "total": r["total"], "created_at": str(r["created_at"])} for r in rows]})


def delete_route(request: Request, sheet_id: str, ctx: TenantContext = Depends(require_perm("task:write"))):
    from app.helpers import require_uuid

    sheet_id = require_uuid(sheet_id, "sheet_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        res = conn.execute("DELETE FROM opportunity_sheets WHERE id = ? AND tenant_id = ?", (sheet_id, ctx.tenant_id))
        if res.rowcount == 0:
            raise ApiError(404, "NOT_FOUND", "Sheet not found")
    return ok_response(request, {"deleted": True})


def register_opportunity_score(app: FastAPI) -> None:
    app.post("/api/v1/opportunities", status_code=201, summary="Score and save an opportunity sheet", tags=["Usage"])(save_route)
    app.get("/api/v1/opportunities", summary="List saved opportunity sheets", tags=["Usage"])(list_route)
    app.delete("/api/v1/opportunities/{sheet_id}", summary="Delete a saved opportunity sheet", tags=["Usage"])(delete_route)
    app.post("/api/v1/opportunities/score", summary="Advisory opportunity score from caller estimates (stores nothing)", tags=["Usage"])(score_route)
