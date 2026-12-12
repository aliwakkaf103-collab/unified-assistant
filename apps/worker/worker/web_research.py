"""Web research for the research agent (M5): search, fetch the top pages, keep numbered sources.

Everything fetched is untrusted data. Reading web content taints the task (see policies.taint), so
nothing derived from it can auto-approve above read-only.
"""
from __future__ import annotations

import json
from typing import Any

from app.helpers import record_audit_event
from app.services.research_quota import SearchQuotaExceeded, consume
from policies.taint import apply_taint, load_input
from providers.search import daily_limit, safe_error, search_enabled

FETCH_TOP = 3
EXCERPT_CHARS = 500


def wanted(task_type: str) -> bool:
    return task_type == "research" and search_enabled()


def web_step(task_title: str) -> dict[str, Any]:
    return {"step_id": "web-1", "order": 0, "tool_name": "web_search", "title": task_title}


def run_web_search(conn, gateway, *, tenant_id: str, task_id: str, query: str, allowed_tools: set[str], autonomy_level, remaining_budget_usd: float, tainted: bool, correlation_id: str) -> dict[str, Any]:
    """Run the quota check, the search and up to FETCH_TOP page fetches. Returns {"output", "sources"}; raises RuntimeError on failure."""
    try:
        left = consume(conn, tenant_id, daily_limit())
    except SearchQuotaExceeded as exc:
        raise RuntimeError(f"QUOTA_EXCEEDED: {exc}") from None
    res = gateway.execute(
        "web_search",
        {"query": query[:300], "limit": 5},
        tenant_id=tenant_id,
        allowed_tools=allowed_tools,
        autonomy_level=autonomy_level,
        remaining_budget_usd=remaining_budget_usd,
        tainted=tainted,
    )
    if not res.ok:
        raise RuntimeError(res.error or "web_search failed")
    results = list(res.output.get("results") or [])
    sources: list[dict[str, Any]] = []
    fetched_pages: list[dict[str, Any]] = []
    for r in results[:FETCH_TOP]:
        page = gateway.execute(
            "web_fetch",
            {"url": r["url"]},
            tenant_id=tenant_id,
            allowed_tools=allowed_tools,
            autonomy_level=autonomy_level,
            remaining_budget_usd=remaining_budget_usd,
            tainted=tainted,
        )
        n = len(sources) + 1
        if page.ok:
            text = str(page.output.get("text") or "")
            sources.append({"n": n, "url": page.output.get("final_url") or r["url"], "title": r.get("title") or page.output.get("title") or "", "fetched_at": page.output.get("fetched_at"), "excerpt": " ".join(text.split())[:EXCERPT_CHARS]})
            fetched_pages.append({"n": n, "text": text[:6000]})
        else:
            record_audit_event(conn, tenant_id=tenant_id, actor_type="agent", actor_id=None, action="web.fetch_failed", resource_type="task", resource_id=task_id, outcome="denied", correlation_id=correlation_id, metadata={"url": str(r["url"])[:300], "error": safe_error(RuntimeError(page.error or ""))})
    record_audit_event(conn, tenant_id=tenant_id, actor_type="agent", actor_id=None, action="web.searched", resource_type="task", resource_id=task_id, outcome="success", correlation_id=correlation_id, metadata={"results": len(results), "sources": len(sources), "searches_left_today": left})
    return {
        "output": {"query": query, "results": results, "pages": fetched_pages, "searches_left_today": left},
        "sources": sources,
    }


def mark_task_tainted(conn, tenant_id: str, task_id: str) -> None:
    row = conn.execute("SELECT input FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, tenant_id)).fetchone()
    if not row:
        return
    current = load_input(row["input"])
    if current.get("tainted") is True:
        return
    conn.execute("UPDATE tasks SET input = ? WHERE id = ? AND tenant_id = ?", (json.dumps(apply_taint({**current, "tainted": True}), ensure_ascii=False), task_id, tenant_id))
