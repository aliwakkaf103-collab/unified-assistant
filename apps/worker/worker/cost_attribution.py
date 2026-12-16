"""F09 Agent cost attribution: spend per agent key (and per task) from usage_records."""
#NOTE (2026-12 audit): no production caller yet; row handling here is not PG-type-safe (datetimes/UUIDs flow out raw) - normalize before wiring up.

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.db import DBConnection


def attribute_costs(conn: DBConnection, *, tenant_id: str, since: str | None = None) -> dict[str, Any]:
    sql = "SELECT agent_key, task_id, tokens_in, tokens_out, cost_usd, is_actual FROM usage_records WHERE tenant_id = ?"
    params: list[Any] = [tenant_id]
    if since:
        sql += " AND created_at >= ?"
        params.append(since)
    rows = conn.execute(sql, params).fetchall()
    agents: dict[str, dict[str, Any]] = defaultdict(lambda: {"calls": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "estimated_calls": 0})
    tasks: dict[str, float] = defaultdict(float)
    for r in rows:
        a = agents[str(r["agent_key"] or "general")]
        a["calls"] += 1
        a["tokens_in"] += int(r["tokens_in"] or 0)
        a["tokens_out"] += int(r["tokens_out"] or 0)
        a["cost_usd"] += float(r["cost_usd"] or 0.0)
        if not r["is_actual"]:
            a["estimated_calls"] += 1
        if r["task_id"]:
            tasks[str(r["task_id"])] += float(r["cost_usd"] or 0.0)
    total = sum(a["cost_usd"] for a in agents.values())
    out_agents = []
    for key, a in sorted(agents.items(), key=lambda kv: -kv[1]["cost_usd"]):
        a = {**a, "cost_usd": round(a["cost_usd"], 6)}
        a["share_pct"] = round(100 * a["cost_usd"] / total, 1) if total else 0.0
        out_agents.append({"agent_key": key, **a})
    return {"total_usd": round(total, 6), "agents": out_agents,
            "top_tasks": sorted(({"task_id": k, "cost_usd": round(v, 6)} for k, v in tasks.items()), key=lambda x: -x["cost_usd"])[:10]}
