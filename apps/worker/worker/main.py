from __future__ import annotations

from app.envutil import env_float
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[3]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.config import settings, validate_security_config
from app.analytics import capture_event
from app.db import DBConnection, db_session, init_db
from app.helpers import enqueue_outbox_event, hash_payload, is_past, parse_json_field, record_audit_event, utc_after, utc_now
from app.observability import log_event, metrics
from app.services.budget import BudgetExceededError, check_budget_before_execution, record_actual_usage
from app.services.planner import build_execution_plan, replan_on_failure
from worker import web_research
from worker import handoff_gate
from worker.agents import resolve_agent_for_task, synthesize_with_agent
from providers.router import ModelRouter
from providers.tool_gateway import ProductionToolGateway
from domain import AutonomyLevel, RiskLevel
from domain.intent import parse_intent
from policies import authorize_action
from policies.taint import is_tainted
from providers import MockModelProvider, ToolGateway
from worker.queue import RedisTaskQueue, compute_backoff_seconds


def _active_tenant_ids() -> list[str]:
    with db_session() as conn:
        rows = conn.execute("SELECT id FROM tenants WHERE status = 'active'").fetchall()
        return [str(r["id"]) for r in rows]


def _utc_plus_seconds(seconds: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")


def reclaim_expired_locks(tenant_id: str, queue: RedisTaskQueue | None = None) -> int:
    """Recover tasks whose worker lease expired."""
    reclaimed = 0
    now = utc_now()
    q = queue or RedisTaskQueue()
    with db_session(tenant_id=tenant_id) as conn:
        stale = conn.execute(
            """
            SELECT id, attempt_count, max_attempts, operation_id, title
            FROM tasks
            WHERE tenant_id = ? AND lock_expires_at IS NOT NULL AND lock_expires_at < ?
              AND status IN ('running', 'retrying')
            """,
            (tenant_id, now),
        ).fetchall()
        for row in stale:
            attempts = int(row["attempt_count"]) + 1
            max_attempts = int(row["max_attempts"])
            if attempts >= max_attempts:
                cur = conn.execute(
                    """
                    UPDATE tasks
                    SET status = 'failed', attempt_count = ?, locked_by = NULL, locked_at = NULL, lock_expires_at = NULL,
                        error_detail = ?, updated_at = ?
                    WHERE id = ? AND tenant_id = ? AND lock_expires_at IS NOT NULL AND lock_expires_at < ?
                    """,
                    (attempts, json.dumps({"reason": "max_attempts_exceeded_after_lock_expiry"}), now, row["id"], tenant_id, now),
                )
                if getattr(cur, "rowcount", 1) == 0:
                    continue  # lease was renewed/released since the SELECT: not ours to reclaim
                q.push_dlq(tenant_id=tenant_id, task_id=str(row["id"]), reason="max_attempts_exceeded_after_lock_expiry")
                metrics.inc("tasks.failed")
            else:
                backoff = compute_backoff_seconds(attempts)
                cur = conn.execute(
                    """
                    UPDATE tasks
                    SET status = 'retrying', attempt_count = ?, next_retry_at = ?,
                        locked_by = NULL, locked_at = NULL, lock_expires_at = NULL, updated_at = ?
                    WHERE id = ? AND tenant_id = ? AND lock_expires_at IS NOT NULL AND lock_expires_at < ?
                    """,
                    (attempts, _utc_plus_seconds(backoff), now, row["id"], tenant_id, now),
                )
                if getattr(cur, "rowcount", 1) == 0:
                    continue
                metrics.inc("tasks.retried")
            log_event("task.lock_reclaimed", tenant_id=tenant_id, task_id=str(row["id"]), attempt=attempts)
            reclaimed += 1
    return reclaimed


def _completion_discarded(conn: DBConnection, *, tenant_id: str, task_id: str, worker_id: str, reason: str) -> None:
    """Audit a terminal write discarded because this worker no longer holds the task lock.

    The task was reclaimed (lease expired) or completed by another worker; the
    stale worker must not record results, push to the DLQ, or notify.
    """
    record_audit_event(
        conn,
        tenant_id=tenant_id,
        actor_type="system",
        actor_id=None,
        action="task.completion_discarded",
        resource_type="task",
        resource_id=task_id,
        outcome="denied",
        metadata={"worker_id": worker_id, "reason": reason},
    )
    metrics.inc("tasks.completion_discarded")
    log_event("task.completion_discarded", tenant_id=tenant_id, task_id=task_id, worker_id=worker_id, reason=reason)


def _claim_task_ids(conn: DBConnection, tenant_id: str, worker_id: str, *, lease_seconds: int = 60, limit: int = 10) -> list[dict[str, Any]]:
    now = utc_now()
    lease_until = _utc_plus_seconds(lease_seconds)

    if conn.dialect == "postgresql":
        rows = conn.execute(
            """
            SELECT * FROM tasks
            WHERE tenant_id = ?
              AND status IN ('pending', 'queued', 'running', 'retrying')
              AND task_type != 'todo'
              AND (locked_by IS NULL OR lock_expires_at < ?)
              AND (next_retry_at IS NULL OR next_retry_at <= ?)
              AND NOT EXISTS (SELECT 1 FROM tasks gp WHERE gp.id = tasks.parent_task_id AND gp.status = 'pending_approval')
            ORDER BY priority ASC, created_at ASC
            FOR UPDATE SKIP LOCKED
            LIMIT ?
            """,
            (tenant_id, now, now, limit),
        ).fetchall()
        claimed: list[dict[str, Any]] = []
        for r in rows:
            conn.execute(
                "UPDATE tasks SET locked_by = ?, locked_at = ?, lock_expires_at = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
                (worker_id, now, lease_until, now, r["id"], tenant_id),
            )
            claimed.append(dict(r))
        return claimed

    # SQLite atomic claim via conditional UPDATE
    candidates = conn.execute(
        """
        SELECT id FROM tasks
        WHERE tenant_id = ?
          AND status IN ('pending', 'queued', 'running', 'retrying')
          AND task_type != 'todo'
          AND (locked_by IS NULL OR lock_expires_at < ?)
          AND (next_retry_at IS NULL OR next_retry_at <= ?)
          AND NOT EXISTS (SELECT 1 FROM tasks gp WHERE gp.id = tasks.parent_task_id AND gp.status = 'pending_approval')
        ORDER BY priority ASC, created_at ASC
        LIMIT ?
        """,
        (tenant_id, now, now, limit),
    ).fetchall()
    claimed_rows: list[dict[str, Any]] = []
    for cand in candidates:
        cur = conn.execute(
            """
            UPDATE tasks
            SET locked_by = ?, locked_at = ?, lock_expires_at = ?, updated_at = ?
            WHERE id = ? AND tenant_id = ? AND (locked_by IS NULL OR lock_expires_at < ?)
            """,
            (worker_id, now, lease_until, now, cand["id"], tenant_id, now),
        )
        if cur.rowcount == 1:
            row = conn.execute("SELECT * FROM tasks WHERE id = ? AND tenant_id = ?", (cand["id"], tenant_id)).fetchone()
            if row:
                claimed_rows.append(dict(row))
    return claimed_rows


def _is_cancelled_or_timed_out(conn: DBConnection, task_id: str, tenant_id: str, deadline_at: str | None) -> str | None:
    row = conn.execute(
        "SELECT cancel_requested_at, status FROM tasks WHERE id = ? AND tenant_id = ?",
        (task_id, tenant_id),
    ).fetchone()
    if not row or row["cancel_requested_at"] is not None or row["status"] == "cancelled":
        return "cancelled"
    if is_past(deadline_at):
        return "expired"
    return None


def _default_model_provider() -> Any:
    if settings.is_production and os.getenv("MODEL_PROVIDER", settings.model_provider).lower() == "mock":
        raise RuntimeError("MockModelProvider is forbidden in production.")
    return MockModelProvider()


def _knowledge_search_handler(payload: dict, *, tenant_id: str) -> dict:
    """Real tenant-scoped knowledge/memory search backing the knowledge_search tool."""
    from app.services.knowledge import hybrid_knowledge_search

    with db_session(tenant_id=tenant_id) as conn:
        items = hybrid_knowledge_search(conn, tenant_id=tenant_id, query=str(payload.get("query", "")), limit=5)
    return {"query": payload.get("query", ""), "matches": items}


def _wire_knowledge_tool(gateway, tenant_id: str) -> None:
    """Re-register knowledge_search with a handler bound to this tenant (ToolDefinition is frozen)."""
    import dataclasses

    tool = gateway._registry.get("knowledge_search")
    if tool is None:
        return
    gateway._registry["knowledge_search"] = dataclasses.replace(
        tool, handler=lambda p, _tid=tenant_id: _knowledge_search_handler(p, tenant_id=_tid)
    )


def process_pending_tasks(
    model_provider: Any | None = None,
    tool_gateway: Any | None = None,
    *,
    worker_id: str | None = None,
    queue: RedisTaskQueue | None = None,
    model_router: ModelRouter | None = None,
) -> int:
    try:
        router = model_router or (None if model_provider is not None else ModelRouter())
    except Exception as router_exc:
        # Misconfigured model access (e.g. a missing API key in production) used
        # to crash every pass and spam the log each poll. Log once per process
        # and skip this pass: tasks stay pending until the config is fixed.
        global _router_config_error_logged
        if not _router_config_error_logged:
            log_event("worker.model_router_config_failed", error_type=type(router_exc).__name__)
            _router_config_error_logged = True
        return 0
    prod_gateway = ProductionToolGateway() if tool_gateway is None else None
    w_id = worker_id or f"worker-{os.getpid()}"
    q = queue or RedisTaskQueue()
    processed = 0

    for tenant_id in _active_tenant_ids():
        try:
            reclaim_expired_locks(tenant_id, queue=q)

            with db_session(tenant_id=tenant_id) as conn:
                # 1. Unblock tasks whose dependencies are all completed
                blocked_tasks = conn.execute("SELECT id, tenant_id FROM tasks WHERE tenant_id = ? AND status = 'blocked' AND COALESCE(CAST(error_detail AS TEXT), '') NOT LIKE '%handoff_denied%' AND NOT EXISTS (SELECT 1 FROM tasks gp WHERE gp.id = tasks.parent_task_id AND gp.status = 'pending_approval')", (tenant_id,)).fetchall()
                for bt in blocked_tasks:
                    incomplete = conn.execute(
                        """
                        SELECT COUNT(*) AS cnt
                        FROM task_dependencies td
                        JOIN tasks dep ON dep.id = td.depends_on_task_id
                        WHERE td.task_id = ? AND dep.status != 'completed'
                        """,
                        (bt["id"],),
                    ).fetchone()["cnt"]
                    if incomplete == 0:
                        conn.execute("UPDATE tasks SET status = 'pending', updated_at = ? WHERE id = ? AND tenant_id = ?", (utc_now(), bt["id"], tenant_id))
                        q.enqueue_task(tenant_id=tenant_id, task_id=str(bt["id"]))

                # 2. Claim tasks atomically and commit lease immediately so API cancellations are never blocked
                tasks = _claim_task_ids(conn, tenant_id, w_id)
                conn.commit()

                for task in tasks:
                    try:
                        task_id = str(task["id"])
                        task_input = parse_json_field(task["input"], default={})
                        plan = parse_json_field(task.get("plan_json"), default={})
                        risk_level = RiskLevel(task_input.get("risk_level", "low"))
                        autonomy = AutonomyLevel(int(task_input.get("autonomy_level", 2)))
                        approved_row = conn.execute(
                            "SELECT id FROM approval_requests WHERE task_id = ? AND status = 'approved' LIMIT 1",
                            (task_id,),
                        ).fetchone()

                        task_tainted = is_tainted(task_input)
                        decision = authorize_action(
                            scope=str(task["project_id"]),
                            allowed_actions={"research", "general", "analysis", "code", "memory", "schedule", "security_audit", "device_action", "communication"},
                            action_type=task["task_type"],
                            risk_level=risk_level,
                            autonomy_level=autonomy,
                            remaining_budget=float(task["budget_max_usd"]) - float(task["cost_usd"]),
                            estimated_cost=0.01,
                            approval_valid=approved_row is not None,
                            tainted=task_tainted,
                        )

                        now = utc_now()
                        if decision.decision == "DENY":
                            cur = conn.execute(
                                "UPDATE tasks SET status = 'failed', locked_by = NULL, lock_expires_at = NULL, error_detail = ?, updated_at = ? WHERE id = ? AND locked_by = ?",
                                (json.dumps({"reason": decision.reason}), now, task_id, w_id),
                            )
                            if getattr(cur, "rowcount", 1) == 0:
                                _completion_discarded(conn, tenant_id=tenant_id, task_id=task_id, worker_id=w_id, reason="policy_deny")
                                continue
                            _insert_task_notification(
                                conn,
                                tenant_id=tenant_id,
                                user_id=str(task["created_by"]),
                                title=f"❌ فشلت: {task['title']}",
                                body=str(decision.reason)[:300],
                                task_id=task_id,
                                now=now,
                            )
                            metrics.inc("tasks.denied")
                            continue

                        if decision.decision == "WAIT_FOR_APPROVAL":
                            existing_req = conn.execute(
                                "SELECT id FROM approval_requests WHERE task_id = ? AND status = 'pending'",
                                (task_id,),
                            ).fetchone()
                            if not existing_req:
                                approval_id = str(uuid4())
                                conn.execute(
                                    """
                                    INSERT INTO approval_requests
                                        (id, tenant_id, project_id, task_id, action_type, risk_level, payload, payload_hash, reason, status, expires_at, created_at)
                                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
                                    """,
                                    (
                                        approval_id,
                                        tenant_id,
                                        task["project_id"],
                                        task_id,
                                        task["task_type"],
                                        risk_level.value,
                                        json.dumps(task_input, ensure_ascii=False),
                                        hash_payload(task_input),
                                        ("Untrusted-source content: human approval required" if decision.reason == "tainted_requires_approval" else "Autonomy policy requires human approval"),
                                        utc_after(24),
                                        now,
                                    ),
                                )
                                cur = conn.execute(
                                    "UPDATE tasks SET status = 'awaiting_approval', locked_by = NULL, lock_expires_at = NULL, updated_at = ? WHERE id = ? AND locked_by = ?",
                                    (now, task_id, w_id),
                                )
                                if getattr(cur, "rowcount", 1) == 0:
                                    _completion_discarded(conn, tenant_id=tenant_id, task_id=task_id, worker_id=w_id, reason="awaiting_approval")
                                    continue
                                enqueue_outbox_event(
                                    conn,
                                    tenant_id=tenant_id,
                                    source="ai.policies",
                                    event_type="approval.requested.v1",
                                    aggregate_type="approval_request",
                                    aggregate_id=approval_id,
                                    correlation_id=str(task["operation_id"]),
                                    data={"approval_id": approval_id, "task_id": task_id, "risk_level": risk_level.value},
                                )
                            else:
                                conn.execute("UPDATE tasks SET locked_by = NULL, lock_expires_at = NULL WHERE id = ? AND locked_by = ?", (task_id, w_id))
                            continue

                        # Build plan if not already attached
                        if not plan or not plan.get("steps"):
                            parsed = parse_intent(task["title"])
                            plan = build_execution_plan(
                                parsed,
                                scope=str(task["project_id"]),
                                autonomy_level=autonomy,
                                remaining_budget=float(task["budget_max_usd"]) - float(task["cost_usd"]),
                            ).to_dict()
                            conn.execute("UPDATE tasks SET plan_json = ?, status = 'running', started_at = COALESCE(started_at, ?) WHERE id = ?", (json.dumps(plan, ensure_ascii=False), now, task_id))

                        # Step-by-step execution with cooperative cancellation & timeout checks
                        step_results: list[dict[str, Any]] = []
                        total_tokens = 0
                        total_cost = 0.0
                        aborted_status: str | None = None
                        step_failed_error: str | None = None

                        steps = sorted(plan.get("steps", []), key=lambda s: int(s.get("order", 0)))
                        if not steps:
                            steps = [{"step_id": "step-1", "order": 1, "tool_name": "knowledge_search", "title": task["title"]}]

                        if web_research.wanted(str(task["task_type"])) and not any(s.get("tool_name") == "web_search" for s in steps):
                            steps = [web_research.web_step(str(task["title"]))] + steps
                        web_sources: list[dict[str, Any]] = []
                        web_note: str | None = None

                        if handoff_gate.enabled():
                            _owner_agent = resolve_agent_for_task(task["task_type"]).agent_key
                            _denied = None
                            for _st in steps:
                                _denied = handoff_gate.check_step(task_type_agent=_owner_agent, step=_st, visited={_owner_agent})
                                if _denied:
                                    break
                            if _denied:
                                from app.telegram_channel import send_telegram_message
                                if not handoff_gate.block_task(conn, tenant_id=tenant_id, task=task, worker_id=w_id, decision=_denied, now=utc_now(), notify=_insert_task_notification, telegram=send_telegram_message):
                                    _completion_discarded(conn, tenant_id=tenant_id, task_id=task_id, worker_id=w_id, reason="handoff_denied")
                                else:
                                    record_audit_event(conn, tenant_id=tenant_id, actor_type="agent", actor_id=None, action="agent.handoff_denied", resource_type="task", resource_id=task_id, outcome="denied", correlation_id=str(task["operation_id"]), metadata={"why": _denied["reason"], "from": _denied["from_agent"], "to": _denied["to_agent"]})
                                processed += 1
                                continue

                        for step in steps:
                            abort_reason = _is_cancelled_or_timed_out(conn, task_id, tenant_id, task.get("deadline_at"))
                            if abort_reason:
                                aborted_status = abort_reason
                                break

                            tool_name = step.get("tool_name", "knowledge_search")
                            try:
                                agent_spec = resolve_agent_for_task(task["task_type"])
                                tool_payload = {"query": task["title"], "step_id": str(step.get("step_id", "step-1"))}
                                if tool_name == "calculator":
                                    tool_payload = {"expression": "1 + 1", "step_id": str(step.get("step_id", "step-1"))}
                                elif tool_name == "document_reader":
                                    tool_payload = {"document_ref": task["title"][:200], "step_id": str(step.get("step_id", "step-1"))}

                                if tool_name == "web_search":
                                    try:
                                        if prod_gateway is None:
                                            raise RuntimeError("SEARCH_UNAVAILABLE: no production gateway")
                                        wr = web_research.run_web_search(
                                            conn, prod_gateway, tenant_id=tenant_id, task_id=task_id, query=str(task["title"]),
                                            allowed_tools=agent_spec.allowed_tools, autonomy_level=autonomy,
                                            remaining_budget_usd=float(task["budget_max_usd"]) - float(task["cost_usd"]),
                                            tainted=task_tainted, correlation_id=str(task["operation_id"]),
                                        )
                                    except RuntimeError as web_exc:
                                        msg = str(web_exc)
                                        if not msg.startswith(("QUOTA_EXCEEDED", "SEARCH_UNAVAILABLE")):
                                            raise
                                        # Web research is optional: answer from tenant knowledge and say why.
                                        web_note = msg[:300]
                                        step_results.append({"step_id": step.get("step_id"), "tool": tool_name, "ok": False, "error": web_note})
                                        continue
                                    web_sources.extend(wr["sources"])
                                    web_research.mark_task_tainted(conn, tenant_id, task_id)
                                    task_tainted = True
                                    step_results.append({"step_id": step.get("step_id"), "tool": tool_name, "ok": True, "output": wr["output"]})
                                    continue
                                if prod_gateway is not None:
                                    _wire_knowledge_tool(prod_gateway, tenant_id)
                                    tool_res = prod_gateway.execute(
                                        tool_name,
                                        tool_payload,
                                        tenant_id=tenant_id,
                                        allowed_tools=agent_spec.allowed_tools,
                                        autonomy_level=autonomy,
                                        remaining_budget_usd=float(task["budget_max_usd"]) - float(task["cost_usd"]),
                                        approval_valid=approved_row is not None,
                                        tainted=task_tainted,
                                    )
                                else:
                                    tool_res = tool_gateway.execute(tool_name, tool_payload)
                                if not tool_res.ok:
                                    raise RuntimeError(tool_res.error or f"Tool {tool_name} failed")
                                record_audit_event(
                                    conn,
                                    tenant_id=tenant_id,
                                    actor_type="agent",
                                    actor_id=None,
                                    action="tool.executed",
                                    resource_type="tool",
                                    resource_id=tool_name,
                                    outcome="success",
                                    correlation_id=str(task["operation_id"]),
                                    metadata={"step_id": step.get("step_id")},
                                )
                                step_results.append({"step_id": step.get("step_id"), "tool": tool_name, "ok": True, "output": tool_res.output})
                            except Exception as exc:
                                step_failed_error = str(exc)
                                plan = replan_on_failure(plan, str(step.get("step_id", "step-1")), step_failed_error)
                                break

                        if aborted_status:
                            partial = {"partial_steps": step_results, "reason": aborted_status}
                            cur = conn.execute(
                                """
                                UPDATE tasks
                                SET status = ?, result = ?, locked_by = NULL, lock_expires_at = NULL, updated_at = ?
                                WHERE id = ? AND tenant_id = ? AND locked_by = ?
                                """,
                                (aborted_status, json.dumps(partial, ensure_ascii=False), utc_now(), task_id, tenant_id, w_id),
                            )
                            if getattr(cur, "rowcount", 1) == 0:
                                _completion_discarded(conn, tenant_id=tenant_id, task_id=task_id, worker_id=w_id, reason=aborted_status)
                                processed += 1
                                continue
                            metrics.inc(f"tasks.{aborted_status}")
                            log_event(f"task.{aborted_status}", tenant_id=tenant_id, task_id=task_id, completed_steps=len(step_results))
                            enqueue_outbox_event(
                                conn,
                                tenant_id=tenant_id,
                                source="ai.tasks",
                                event_type=f"task.{aborted_status}.v1",
                                aggregate_type="task",
                                aggregate_id=task_id,
                                correlation_id=str(task["operation_id"]),
                                data={"task_id": task_id, "completed_steps": len(step_results)},
                            )
                            capture_event(
                                f"task_{aborted_status}",
                                str(task["created_by"]),
                                {"task_type": task["task_type"], "completed_steps": len(step_results)},
                            )
                            processed += 1
                            continue

                        if step_failed_error:
                            _handle_task_failure(
                                conn,
                                q,
                                tenant_id=tenant_id,
                                task=task,
                                plan=plan,
                                error=step_failed_error,
                                step_results=step_results,
                                worker_id=w_id,
                            )
                            processed += 1
                            continue

                        # Check tenant budget before model synthesis
                        agent_spec = resolve_agent_for_task(task["task_type"])
                        try:
                            budget_info = check_budget_before_execution(conn, tenant_id=tenant_id, estimated_cost_usd=0.001)
                        except BudgetExceededError as b_exc:
                            cur = conn.execute(
                                "UPDATE tasks SET status = 'failed', error_detail = ?, locked_by = NULL, lock_expires_at = NULL, updated_at = ? WHERE id = ? AND locked_by = ?",
                                (json.dumps({"reason": str(b_exc)}), utc_now(), task_id, w_id),
                            )
                            if getattr(cur, "rowcount", 1) == 0:
                                _completion_discarded(conn, tenant_id=tenant_id, task_id=task_id, worker_id=w_id, reason="budget_exceeded")
                                continue
                            _insert_task_notification(
                                conn,
                                tenant_id=tenant_id,
                                user_id=str(task["created_by"]),
                                title=f"❌ فشلت: {task['title']}",
                                body=str(b_exc)[:300],
                                task_id=task_id,
                                now=utc_now(),
                            )
                            metrics.inc("tasks.budget_blocked")
                            capture_event(
                                "task_failed",
                                str(task["created_by"]),
                                {"task_type": task["task_type"], "failure_class": "budget_exceeded"},
                            )
                            continue

                        if router is not None:
                            synth = synthesize_with_agent(
                                agent=agent_spec,
                                tenant_id=tenant_id,
                                task_title=task["title"],
                                step_outputs=step_results,
                                router=router,
                                remaining_budget_usd=min(float(task["budget_max_usd"]) - float(task["cost_usd"]), budget_info["remaining_daily_usd"]),
                            )
                            total_tokens += int(synth["tokens_in"]) + int(synth["tokens_out"])
                            total_cost += float(synth["cost_usd"])
                            record_actual_usage(
                                conn,
                                tenant_id=tenant_id,
                                user_id=str(task["created_by"]),
                                project_id=str(task["project_id"]),
                                task_id=task_id,
                                agent_key=agent_spec.agent_key,
                                provider=synth["provider"],
                                model=synth["model"],
                                tokens_in=int(synth["tokens_in"]),
                                tokens_out=int(synth["tokens_out"]),
                                cost_usd=float(synth["cost_usd"]),
                                is_actual=bool(synth["is_actual_usage"]),
                            )
                            result_payload = {
                                "summary": synth["summary"],
                                "provider": synth["provider"],
                                "model": synth["model"],
                                "agent_key": synth["agent_key"],
                                "route_reason": synth["route_reason"],
                                "tokens_used": total_tokens,
                                "steps": step_results,
                            }
                            if web_sources:
                                result_payload["sources"] = web_sources
                            if web_note:
                                result_payload["web_search_note"] = web_note
                        else:
                            model_res = model_provider.generate(
                                prompt=f"{task['title']}: {json.dumps(task_input, ensure_ascii=False)}",
                                context={"steps": step_results},
                            )
                            total_tokens += model_res.tokens_used
                            total_cost += model_res.cost_usd
                            result_payload = {
                                "summary": model_res.content,
                                "model": model_res.model,
                                "tokens_used": total_tokens,
                                "steps": step_results,
                            }
                        done_at = utc_now()
                        cur = conn.execute(
                            """
                            UPDATE tasks
                            SET status = 'completed', result = ?, plan_json = ?, attempt_count = attempt_count + 1,
                                cost_usd = cost_usd + ?, completed_at = ?, locked_by = NULL, lock_expires_at = NULL, updated_at = ?
                            WHERE id = ? AND tenant_id = ? AND locked_by = ? AND cancel_requested_at IS NULL AND status != 'cancelled'
                            """,
                            (json.dumps(result_payload, ensure_ascii=False), json.dumps(plan, ensure_ascii=False), total_cost, done_at, done_at, task_id, tenant_id, w_id),
                        )
                        if getattr(cur, "rowcount", 1) == 0:
                            lost = conn.execute(
                                "SELECT cancel_requested_at, status FROM tasks WHERE id = ? AND tenant_id = ?",
                                (task_id, tenant_id),
                            ).fetchone()
                            if not lost or (lost["cancel_requested_at"] is None and lost["status"] != "cancelled"):
                                # Lock lost to a reclaim: another worker owns this task now.
                                _completion_discarded(conn, tenant_id=tenant_id, task_id=task_id, worker_id=w_id, reason="completed_after_reclaim")
                                processed += 1
                                continue
                            # Cancelled while the model was synthesizing: honor the cancel instead of overwriting it with 'completed'.
                            conn.execute(
                                "UPDATE tasks SET status = 'cancelled', result = ?, cost_usd = cost_usd + ?, locked_by = NULL, lock_expires_at = NULL, updated_at = ? WHERE id = ? AND tenant_id = ? AND locked_by = ?",
                                (json.dumps({"partial_steps": step_results, "reason": "cancelled"}, ensure_ascii=False), total_cost, done_at, task_id, tenant_id, w_id),
                            )
                            metrics.inc("tasks.cancelled")
                            log_event("task.cancelled", tenant_id=tenant_id, task_id=task_id, completed_steps=len(step_results))
                            processed += 1
                            continue
                        record_audit_event(
                            conn,
                            tenant_id=tenant_id,
                            actor_type="system",
                            actor_id=None,
                            action="task.completed",
                            resource_type="task",
                            resource_id=task_id,
                            outcome="success",
                            correlation_id=str(task["operation_id"]),
                            metadata={"cost_usd": total_cost, "worker_id": w_id},
                        )
                        enqueue_outbox_event(
                            conn,
                            tenant_id=tenant_id,
                            source="ai.tasks",
                            event_type="task.completed.v1",
                            aggregate_type="task",
                            aggregate_id=task_id,
                            correlation_id=str(task["operation_id"]),
                            data={"task_id": task_id, "cost_usd": total_cost},
                        )
                        metrics.inc("tasks.completed")
                        capture_event(
                            "task_completed",
                            str(task["created_by"]),
                            {
                                "task_type": task["task_type"],
                                "cost_usd": round(total_cost, 6),
                                "tokens_used": total_tokens,
                            },
                        )
                        _deliver_task_result_to_chat(conn, tenant_id=tenant_id, task=task, result_payload=result_payload, done_at=done_at)
                        log_event("task.completed", tenant_id=tenant_id, task_id=task_id, worker_id=w_id, cost_usd=total_cost)
                        processed += 1
                    except Exception as task_exc:  # noqa: BLE001 - one bad task must not strand the batch
                        # Without this, an unexpected error (e.g. the model call in
                        # synthesis) escaped to the tenant handler: the task locked
                        # and reclaimed forever, and the whole pass's commit was lost.
                        try:
                            conn.rollback()  # drop this task's partial writes; earlier tasks already committed in finally
                        except Exception:
                            pass
                        log_event("task.unexpected_error", tenant_id=tenant_id, task_id=str(task["id"]), error_type=type(task_exc).__name__)
                        _handle_task_failure(
                            conn,
                            q,
                            tenant_id=tenant_id,
                            task=task,
                            plan=parse_json_field(task.get("plan_json"), default={}),
                            error=f"{type(task_exc).__name__}: {task_exc}",
                            step_results=[],
                            worker_id=w_id,
                        )
                        processed += 1
                    finally:
                        # Commit each task's outcome before the next one: the pass runs in a
                        # single db_session transaction, so without this the rollback above
                        # would also discard every other task finished earlier in the pass.
                        conn.commit()
        except Exception as exc:  # noqa: BLE001 - one bad tenant must not starve the others
            log_event("worker.tenant_process_failed", tenant_id=tenant_id, error_type=type(exc).__name__, error=str(exc)[:300])
    return processed


# User-facing failure texts: localized and free of internal error detail. Raw
# errors live in tasks.error_detail and the DLQ only, never in notifications.
TASK_FAILURE_NOTIFICATION_BODY = (
    "ما قدرت أكمل هالمهمة بسبب مشكلة تقنية. التفاصيل التقنية محفوظة بسجل المهمة.\n"
    "I couldn't complete this task because of a technical problem. The technical details are kept in the task record."
)
TASK_FAILURE_CHAT_TEXT = (
    "⚠️ ما قدرت أكمل المهمة: {title}\n"
    "Sorry, I couldn't complete this task. You can retry it from the tasks list."
)

_router_config_error_logged = False


def _handle_task_failure(conn: DBConnection, q: RedisTaskQueue, *, tenant_id: str, task: Any, plan: dict[str, Any], error: str, step_results: list[dict[str, Any]], worker_id: str | None = None) -> bool:
    """Returns False when the terminal write was discarded (lock lost to a reclaim)."""
    """Shared attempt/backoff/DLQ path for step failures and unexpected per-task exceptions.

    Retries with backoff up to max_attempts, then marks the task failed, pushes
    it to the DLQ, notifies with a localized safe body, and posts a failure
    bubble to the creator's chat.
    """
    task_id = str(task["id"])
    attempts = int(task["attempt_count"]) + 1
    max_attempts = int(task.get("max_attempts") or 3)
    if attempts >= max_attempts:
        cur = conn.execute(
            """
            UPDATE tasks
            SET status = 'failed', attempt_count = ?, plan_json = ?, error_detail = ?,
                locked_by = NULL, lock_expires_at = NULL, updated_at = ?
            WHERE id = ? AND (locked_by IS NULL OR locked_by = ?)
            """,
            (attempts, json.dumps(plan, ensure_ascii=False), json.dumps({"error": error}), utc_now(), task_id, worker_id),
        )
        if worker_id is not None and getattr(cur, "rowcount", 1) == 0:
            _completion_discarded(conn, tenant_id=tenant_id, task_id=task_id, worker_id=worker_id, reason="failed_after_reclaim")
            return False
        q.push_dlq(tenant_id=tenant_id, task_id=task_id, reason=str(error)[:500], payload={"step_results": step_results})
        now = utc_now()
        _insert_task_notification(
            conn,
            tenant_id=tenant_id,
            user_id=str(task["created_by"]),
            title=f"❌ فشلت: {task['title']}",
            body=TASK_FAILURE_NOTIFICATION_BODY,
            task_id=task_id,
            now=now,
        )
        _deliver_task_failure_to_chat(conn, tenant_id=tenant_id, task=task, done_at=now)
        metrics.inc("tasks.failed")
        capture_event(
            "task_failed",
            str(task["created_by"]),
            {"task_type": task["task_type"], "failure_class": "execution_error", "attempt_count": attempts},
        )
    else:
        backoff = compute_backoff_seconds(attempts)
        cur = conn.execute(
            """
            UPDATE tasks
            SET status = 'retrying', attempt_count = ?, plan_json = ?, next_retry_at = ?,
                error_detail = ?, locked_by = NULL, lock_expires_at = NULL, updated_at = ?
            WHERE id = ? AND (locked_by IS NULL OR locked_by = ?)
            """,
            (attempts, json.dumps(plan, ensure_ascii=False), _utc_plus_seconds(backoff), json.dumps({"error": error}), utc_now(), task_id, worker_id),
        )
        if worker_id is not None and getattr(cur, "rowcount", 1) == 0:
            _completion_discarded(conn, tenant_id=tenant_id, task_id=task_id, worker_id=worker_id, reason="retry_after_reclaim")
            return False
        metrics.inc("tasks.retried")
    log_event("task.step_failed", tenant_id=tenant_id, task_id=task_id, attempt=attempts, error=str(error)[:300])
    return True


def _deliver_task_failure_to_chat(conn: DBConnection, *, tenant_id: str, task: Any, done_at: str) -> None:
    """Post a localized failure bubble in the creator's most recent conversation.

    Mirrors _deliver_task_result_to_chat so a permanently failed task is visible
    where the user actually looks. No conversation, no bubble: the notification
    still carries the signal. Never breaks the failure path on error.
    """
    try:
        created_by = str(task["created_by"])
        conv = conn.execute(
            "SELECT id FROM conversations WHERE tenant_id = ? AND created_by = ? AND deleted_at IS NULL ORDER BY updated_at DESC LIMIT 1",
            (tenant_id, created_by),
        ).fetchone()
        if not conv:
            return
        conv_id = str(conv["id"])
        content = TASK_FAILURE_CHAT_TEXT.format(title=str(task["title"]))
        seq_row = conn.execute(
            "SELECT COALESCE(MAX(sequence_no), 0) AS max_seq FROM messages WHERE tenant_id = ? AND conversation_id = ?",
            (tenant_id, conv_id),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO messages (id, tenant_id, conversation_id, sequence_no, sender_type, sender_id, content, attachments, created_at)
            VALUES (?, ?, ?, ?, 'agent', NULL, ?, '[]', ?)
            """,
            (str(uuid4()), tenant_id, conv_id, int(seq_row["max_seq"]) + 1, content, done_at),
        )
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (done_at, conv_id))
        log_event("task.failure_delivered_to_chat", tenant_id=tenant_id, task_id=str(task["id"]), conversation_id=conv_id)
    except Exception:
        log_event("task.chat_failure_delivery_failed", tenant_id=tenant_id, task_id=str(task["id"]))


def _insert_task_notification(conn: DBConnection, *, tenant_id: str, user_id: str, title: str, body: str, task_id: str, now: str) -> None:
    """Create an in-app notification row; never breaks the worker loop."""
    try:
        from app.notification_prefs import notification_enabled
        from app.quiet_hours import quiet_now

        if not notification_enabled(conn, tenant_id=tenant_id, user_id=user_id, notification_type="task"):
            return  # the user switched task notifications off
        payload = {"task_id": task_id}
        if quiet_now(conn, tenant_id=tenant_id, user_id=user_id):
            payload["quiet"] = True  # M8: stored, but silenced (no bell badge) until the quiet window ends
        conn.execute(
            """
            INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, created_at)
            VALUES (?, ?, ?, 'task', ?, ?, ?, ?)
            """,
            (str(uuid4()), tenant_id, user_id, title, body, json.dumps(payload, ensure_ascii=False), now),
        )
    except Exception:
        log_event("task.notification_failed", tenant_id=tenant_id, task_id=task_id)


def _deliver_task_result_to_chat(conn: DBConnection, *, tenant_id: str, task: Any, result_payload: dict[str, Any], done_at: str) -> None:
    """Post a completed task's result as an agent message in the creator's chat.

    Ali complained that tasks showed only "completed" with no visible result;
    delivering the summary into chat makes every finished task visible where he
    actually looks. Uses the creator's most recent conversation, or creates a
    "Task results" one. Never breaks task completion on failure.
    """
    try:
        summary = str(result_payload.get("summary", "")).strip()
        if not summary:
            return
        title = str(task["title"])
        created_by = str(task["created_by"])
        conv = conn.execute(
            "SELECT id FROM conversations WHERE tenant_id = ? AND created_by = ? AND deleted_at IS NULL ORDER BY updated_at DESC LIMIT 1",
            (tenant_id, created_by),
        ).fetchone()
        if conv:
            conv_id = str(conv["id"])
        else:
            conv_id = str(uuid4())
            conn.execute(
                """
                INSERT INTO conversations (id, tenant_id, project_id, title, created_by, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (conv_id, tenant_id, str(task["project_id"]), "Task results", created_by, done_at, done_at),
            )
        model = str(result_payload.get("model", "")).strip()
        tokens = result_payload.get("tokens_used")
        footer_parts = [part for part in (model, f"{tokens} tokens" if tokens else "") if part]
        footer = "\n\n- " + " | ".join(footer_parts) if footer_parts else ""
        content = f"✅ خلصت المهمة: {title}\n\n{summary}{footer}"
        seq_row = conn.execute(
            "SELECT COALESCE(MAX(sequence_no), 0) AS max_seq FROM messages WHERE tenant_id = ? AND conversation_id = ?",
            (tenant_id, conv_id),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO messages (id, tenant_id, conversation_id, sequence_no, sender_type, sender_id, content, attachments, created_at)
            VALUES (?, ?, ?, ?, 'agent', NULL, ?, '[]', ?)
            """,
            (str(uuid4()), tenant_id, conv_id, int(seq_row["max_seq"]) + 1, content, done_at),
        )
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (done_at, conv_id))
        _insert_task_notification(
            conn,
            tenant_id=tenant_id,
            user_id=created_by,
            title=f"✅ خلصت: {title}",
            body=summary[:300],
            task_id=str(task["id"]),
            now=done_at,
        )
        log_event("task.result_delivered_to_chat", tenant_id=tenant_id, task_id=str(task["id"]), conversation_id=conv_id)
    except Exception:
        log_event("task.chat_delivery_failed", tenant_id=tenant_id, task_id=str(task["id"]))


def dispatch_outbox_events(queue: RedisTaskQueue | None = None, *, require_broker: bool = False) -> int:
    dispatched = 0
    q = queue or RedisTaskQueue()
    broker_up = q.is_available()

    for tenant_id in _active_tenant_ids():
        try:
            with db_session(tenant_id=tenant_id) as conn:
                now = utc_now()
                events = conn.execute(
                    """
                    SELECT * FROM outbox_events
                    WHERE tenant_id = ? AND published_at IS NULL AND next_attempt_at <= ?
                    ORDER BY created_at ASC LIMIT 50
                    """,
                    (tenant_id, now),
                ).fetchall()
                for ev in events:
                    payload_str = ev["payload"] if isinstance(ev["payload"], str) else json.dumps(ev["payload"], ensure_ascii=False)
                    if broker_up:
                        ok = q.publish_event(tenant_id=tenant_id, event_type=ev["event_type"], payload_json=payload_str)
                        if ok:
                            conn.execute(
                                "UPDATE outbox_events SET published_at = ?, attempts = attempts + 1, last_error = NULL WHERE id = ?",
                                (now, ev["id"]),
                            )
                            dispatched += 1
                            continue
                    elif not require_broker:
                        # Local standalone mode without Redis broker: record local dispatch
                        conn.execute(
                            "UPDATE outbox_events SET published_at = ?, attempts = attempts + 1 WHERE id = ?",
                            (now, ev["id"]),
                        )
                        dispatched += 1
                        continue

                    # Redis down or publish failed when broker is required -> backoff retry, never drop event!
                    attempts = int(ev["attempts"]) + 1
                    backoff = compute_backoff_seconds(attempts)
                    conn.execute(
                        "UPDATE outbox_events SET attempts = ?, next_attempt_at = ?, last_error = ? WHERE id = ?",
                        (attempts, _utc_plus_seconds(backoff), "redis_broker_unavailable", ev["id"]),
                    )
                    metrics.inc("outbox.retry_scheduled")
        except Exception as exc:  # noqa: BLE001 - one bad tenant must not starve the others
            log_event("worker.tenant_outbox_failed", tenant_id=tenant_id, error_type=type(exc).__name__)
    return dispatched


def check_stale_agent_heartbeats() -> int:
    marked = 0
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=settings.heartbeat_stale_seconds)).isoformat().replace("+00:00", "Z")
    for tenant_id in _active_tenant_ids():
        try:
            with db_session(tenant_id=tenant_id) as conn:
                stale = conn.execute(
                    "SELECT id, tenant_id FROM agent_instances WHERE tenant_id = ? AND state = 'running' AND last_heartbeat_at < ?",
                    (tenant_id, cutoff),
                ).fetchall()
                now = utc_now()
                for row in stale:
                    cur = conn.execute(
                        "UPDATE agent_instances SET state = 'degraded', updated_at = ? WHERE id = ? AND tenant_id = ? "
                        "AND state = 'running' AND last_heartbeat_at < ?",
                        (now, row["id"], tenant_id, cutoff),
                    )
                    if getattr(cur, "rowcount", 1) == 0:
                        continue  # agent heartbeated or changed state since the SELECT
                    marked += 1
        except Exception as exc:  # noqa: BLE001 - one bad tenant must not starve the others
            log_event("worker.tenant_heartbeat_check_failed", tenant_id=tenant_id, error_type=type(exc).__name__)
    return marked


def run_gmail_maintenance_safely() -> dict[str, int] | None:
    """G01 in the worker loop (free tier, no Render cron). Never raises."""
    try:
        from app.services.gmail_token_maintenance import run_gmail_token_maintenance

        stats = run_gmail_token_maintenance()
        log_event("worker.gmail_token_maintenance", **{k: int(v) for k, v in (stats or {}).items()})
        return stats
    except BaseException as exc:  # noqa: BLE001 - must never take down the loop
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        log_event("worker.gmail_token_maintenance_failed", error_type=type(exc).__name__)
        return None


GMAIL_MAINTENANCE_INTERVAL_SECONDS = env_float("A30_GMAIL_MAINTENANCE_INTERVAL_SECONDS", 21600)

RETENTION_SWEEP_INTERVAL_SECONDS = env_float("A30_RETENTION_SWEEP_INTERVAL_SECONDS", 21600)


def run_retention_sweep_safely() -> dict | None:
    """S25 in the worker loop (free tier, no Render cron). Real purge, never raises."""
    try:
        from app.services.conversation_retention import sweep_soft_deleted_conversations

        report = sweep_soft_deleted_conversations(dry_run=False)
        log_event("worker.conversation_retention", purged=int(report.get("purged", 0)), messages_purged=int(report.get("messages_purged", 0)))
        return report
    except BaseException as exc:  # noqa: BLE001 - must never take down the loop
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        log_event("worker.conversation_retention_failed", error_type=type(exc).__name__)
CREDENTIAL_SWEEP_INTERVAL_SECONDS = env_float("A30_CREDENTIAL_SWEEP_INTERVAL_SECONDS", 86400)

REMINDER_DELIVERY_INTERVAL_SECONDS = env_float("A30_REMINDER_DELIVERY_INTERVAL_SECONDS", 60)
BRIEF_DELIVERY_INTERVAL_SECONDS = env_float("A30_BRIEF_DELIVERY_INTERVAL_SECONDS", 60)


def run_brief_delivery_safely() -> int | None:
    """Deliver due daily briefs to subscribers (Telegram or notification). Never raises."""
    try:
        from app.unified_brief import deliver_due_briefs

        sent = deliver_due_briefs()
        if sent:
            log_event("worker.brief_delivery", sent=sent)
        return sent
    except BaseException as exc:  # noqa: BLE001 - must never take down the loop
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        log_event("worker.brief_delivery_failed", error_type=type(exc).__name__)
        return None


def run_reminder_delivery_safely() -> int | None:
    """Deliver due per-user reminders to their channel: Telegram when the user has
    an active link, else an in-app 'reminder' notification row. Never raises."""
    try:
        from app.telegram_channel import send_telegram_message
        from app.unified_reminders import deliver_due_reminders

        async def _send(tenant_id: str, user_id: str, text: str) -> None:
            with db_session(tenant_id=tenant_id) as conn:
                link = conn.execute(
                    "SELECT chat_id FROM telegram_links WHERE tenant_id = ? AND user_id = ? AND revoked_at IS NULL ORDER BY created_at DESC LIMIT 1",
                    (tenant_id, user_id),
                ).fetchone()
                if link:
                    send_telegram_message(str(link["chat_id"]), text)
                    return
                conn.execute(
                    """
                    INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, created_at)
                    VALUES (?, ?, ?, 'reminder', ?, ?, ?, ?)
                    """,
                    (str(uuid4()), tenant_id, user_id, "تذكير", text, "{}", utc_now()),
                )

        delivered = deliver_due_reminders(_send)
        if delivered:
            log_event("worker.reminder_delivery", delivered=delivered)
        return delivered
    except BaseException as exc:  # noqa: BLE001 - must never take down the loop
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        log_event("worker.reminder_delivery_failed", error_type=type(exc).__name__)
        return None


def run_credential_sweep_safely() -> dict | None:
    """Delete long-expired token/replay rows (margin in credential_sweep). Never raises."""
    try:
        from app.services.credential_sweep import sweep_expired_credentials

        report = sweep_expired_credentials(dry_run=False)
        log_event("worker.credential_sweep", total=int(report.get("total", 0)))
        return report
    except BaseException as exc:  # noqa: BLE001 - must never take down the loop
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        log_event("worker.credential_sweep_failed", error_type=type(exc).__name__)
        return None


BUDGET_WARN_INTERVAL_SECONDS = env_float("A30_BUDGET_WARN_INTERVAL_SECONDS", 3600)


def run_budget_warnings_safely() -> dict | None:
    """P19 in the worker loop (free tier, no Render cron). Never raises."""
    try:
        from app.services.budget_warnings import run_budget_warnings

        stats = run_budget_warnings()
        log_event("worker.budget_warnings", **{k: int(v) for k, v in (stats or {}).items()})
        return stats
    except BaseException as exc:  # noqa: BLE001 - must never take down the loop
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        log_event("worker.budget_warnings_failed", error_type=type(exc).__name__)
        return None


SUPERVISOR_SCAN_ENABLED = os.getenv("A30_SUPERVISOR_SCAN_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
SUPERVISOR_SCAN_INTERVAL_SECONDS = env_float("A30_SUPERVISOR_SCAN_INTERVAL_SECONDS", 300)


def run_supervisor_scan_safely(enabled: bool | None = None) -> int | None:
    """M7: record supervisor findings for every active tenant. Off unless A30_SUPERVISOR_SCAN_ENABLED is set.
    Only records findings (never touches tasks). Never raises. Returns findings opened, or None when off/failed."""
    if not (SUPERVISOR_SCAN_ENABLED if enabled is None else enabled):
        return None
    try:
        from app.agent_registry import supervisor_scan

        opened = 0
        for tenant_id in _active_tenant_ids():
            with db_session(tenant_id=tenant_id) as conn:
                opened += len(supervisor_scan(conn, tenant_id))
        log_event("worker.supervisor_scan", opened=opened)
        return opened
    except BaseException as exc:  # noqa: BLE001 - must never take down the loop
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        log_event("worker.supervisor_scan_failed", error_type=type(exc).__name__)


MONITORS_ENABLED = os.getenv("A30_MONITORS_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
MONITORS_INTERVAL_SECONDS = env_float("A30_MONITORS_INTERVAL_SECONDS", 900)


def run_monitors_safely(enabled: bool | None = None) -> dict | None:
    """M8: stuck-task and site-down watchers. Off unless A30_MONITORS_ENABLED is set. Never raises."""
    if not (MONITORS_ENABLED if enabled is None else enabled):
        return None
    try:
        from app.services.monitors import run_monitors

        stats = run_monitors()
        log_event("worker.monitors", **{k: int(v) for k, v in stats.items()})
        return stats
    except BaseException as exc:  # noqa: BLE001 - must never take down the loop
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        log_event("worker.monitors_failed", error_type=type(exc).__name__)
        return None


WORKER_IDLE_MAX_SECONDS = env_float("WORKER_IDLE_MAX_SECONDS", 60)
WORKER_IDLE_MIN_SECONDS = env_float("WORKER_IDLE_MIN_SECONDS", 5)


def next_poll_delay(base: float, current: float, had_work: bool, *, idle_min: float | None = None, idle_max: float | None = None) -> float:
    """Idle backoff so a free-tier database can suspend: busy cycles poll at ``base``;
    idle cycles start at ``idle_min`` and double up to ``idle_max``."""
    lo = WORKER_IDLE_MIN_SECONDS if idle_min is None else idle_min
    hi = WORKER_IDLE_MAX_SECONDS if idle_max is None else idle_max
    if had_work:
        return base
    return min(max(hi, base), max(current * 2, lo, base))


def run_forever(*, embedded: bool = False) -> None:
    """Worker loop. embedded=True is the in-API-process mode (see app/embedded_worker.py): the API already
    validated config and initialised the DB, idle polling is long and poke()-woken, and an in-process heartbeat
    feeds /readyz because there is no Redis."""
    if embedded:
        from app import embedded_worker as ew
    else:
        ew = None
        validate_security_config()
        init_db()
    q = RedisTaskQueue()
    provider_name = os.getenv("MODEL_PROVIDER", settings.model_provider).strip().lower()
    log_event(
        "worker.started",
        worker_id=f"worker-{os.getpid()}",
        provider=provider_name,
        redis_configured=bool(os.getenv("REDIS_URL", "").strip()),
        poll_interval_seconds=settings.worker_poll_interval,
    )
    last_heartbeat = 0.0
    last_gmail_maintenance = 0.0
    delay = settings.worker_poll_interval
    last_retention_sweep = 0.0
    last_budget_warn = 0.0
    last_credential_sweep = 0.0
    last_supervisor_scan = 0.0
    last_monitors = 0.0
    last_reminder_delivery = 0.0
    while ew is None or not ew.should_stop():
        had_work = False
        if time.monotonic() - last_gmail_maintenance >= GMAIL_MAINTENANCE_INTERVAL_SECONDS or last_gmail_maintenance == 0.0:
            last_gmail_maintenance = time.monotonic()
            run_gmail_maintenance_safely()
        if time.monotonic() - last_retention_sweep >= RETENTION_SWEEP_INTERVAL_SECONDS or last_retention_sweep == 0.0:
            last_retention_sweep = time.monotonic()
            run_retention_sweep_safely()
        if time.monotonic() - last_credential_sweep >= CREDENTIAL_SWEEP_INTERVAL_SECONDS or last_credential_sweep == 0.0:
            last_credential_sweep = time.monotonic()
            run_credential_sweep_safely()
        if time.monotonic() - last_budget_warn >= BUDGET_WARN_INTERVAL_SECONDS or last_budget_warn == 0.0:
            last_budget_warn = time.monotonic()
            run_budget_warnings_safely()
        if SUPERVISOR_SCAN_ENABLED and (last_supervisor_scan == 0.0 or time.monotonic() - last_supervisor_scan >= SUPERVISOR_SCAN_INTERVAL_SECONDS):
            last_supervisor_scan = time.monotonic()
            run_supervisor_scan_safely()
        if MONITORS_ENABLED and (last_monitors == 0.0 or time.monotonic() - last_monitors >= MONITORS_INTERVAL_SECONDS):
            last_monitors = time.monotonic()
            run_monitors_safely()
        if last_reminder_delivery == 0.0 or time.monotonic() - last_reminder_delivery >= REMINDER_DELIVERY_INTERVAL_SECONDS:
            last_reminder_delivery = time.monotonic()
            run_reminder_delivery_safely()
            run_brief_delivery_safely()
        stamp = getattr(q, "record_worker_heartbeat", None)  # tolerate stub queues
        if callable(stamp):
            stamp()
        if ew is not None:
            ew.beat()
        try:
            processed = process_pending_tasks(queue=q)
            dispatched = dispatch_outbox_events(queue=q, require_broker=settings.is_production)
            stale_agents = check_stale_agent_heartbeats()
            had_work = bool(processed or dispatched or stale_agents)
            now = time.monotonic()
            if processed or dispatched or stale_agents or now - last_heartbeat >= 60:
                log_event(
                    "worker.heartbeat",
                    worker_id=f"worker-{os.getpid()}",
                    processed_tasks=processed,
                    dispatched_events=dispatched,
                    stale_agents_marked=stale_agents,
                )
                last_heartbeat = now
        except Exception as exc:
            log_event(
                "worker.loop_failed",
                worker_id=f"worker-{os.getpid()}",
                error_type=type(exc).__name__,
            )
        if ew is not None:
            # Busy: poll quickly. Idle: sleep long (lets free Neon suspend); poke() wakes this early.
            ew.wait_for_work(settings.worker_poll_interval if had_work else ew.idle_seconds())
            continue
        delay = next_poll_delay(settings.worker_poll_interval, delay, had_work)
        time.sleep(delay)


if __name__ == "__main__":
    run_forever()
