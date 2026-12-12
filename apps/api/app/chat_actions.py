"""Conversational task and plan tools for the owner's Telegram chat (stage 2).

Gemini only proposes {tool, args}. This module owns the allowlist: unknown tools and bad args are refused, every call goes
through the same handlers and audit log as the web API, and outward or destructive tools wait for an explicit yes.
"""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from app.db import db_session
from app.deps import ApiError
from app.helpers import record_audit_event
from domain import AutonomyLevel, TenantContext

TASK_STATUSES = ("pending", "queued", "running", "completed", "failed", "cancelled", "blocked")

# name -> (args help, needs_confirm)
TOOLS: dict[str, tuple[str, bool]] = {
    "task.list": ('{"status": optional one of pending|running|completed|failed|cancelled|blocked, "q": optional title text to search, "sort": optional "priority", "limit": 1-15}', False),
    "task.get": ('{"ref": task id prefix or part of the title, or "last" for the newest task}', False),
    "task.create": ('{"title": str, "priority": 1-5 optional, "notes": str optional, "run": true only when A30 itself should work on it; default is a personal to-do the worker never runs}', False),
    "task.retry": ('{"ref": task id prefix or part of the title}', False),
    "task.update": ('{"ref": task id prefix or part of the title, "title": optional new title, "priority": 1-5 optional, "notes": optional}  (only tasks not started yet)', False),
    "task.complete": ('{"ref": task id prefix or part of the title}  (mark a not-yet-started task as done)', False),
    "task.delete": ('{"ref": task id prefix or part of the title}  (removes a task that is not running; asks the owner to confirm)', True),
    "task.cancel": ('{"ref": task id prefix or part of the title}', True),
    "time.now": ('{"tz": optional IANA zone, default Asia/Damascus}  (current date, time and weekday; use this instead of guessing)', False),
    "math.calc": ('{"expr": str}  (exact arithmetic: + - * / // % ** and parentheses; use this for any calculation)', False),
    "date.diff": ('{"from": "YYYY-MM-DD", "to": "YYYY-MM-DD" or "today"}  (days between two dates)', False),
    "plan.preview": ('{"prompt": str}  (shows the plan A30 would make, creates nothing)', False),
}
from app import answer_tools as _answer_tools  # noqa: E402

for _name, (_hint, _fn) in _answer_tools.TOOLS.items():
    TOOLS[_name] = (_hint, False)
# Stage 3: one gateway tool over a fixed catalog of site API operations. The call runs in-process as the owner (short-lived
# token), so permissions, validation and audit are exactly the web API's. op -> (method, path, hint, needs_confirm)
API_OPS: dict[str, tuple[str, str, str, bool]] = {
    "contacts.list": ("GET", "/contacts", 'query {"q"}', False),
    "contacts.search": ("GET", "/contacts/search", 'query {"q","tag","limit"}', False),
    "contacts.create": ("POST", "/contacts", 'body {"name" required,"email","phone","notes"}', False),
    "contacts.update": ("PATCH", "/contacts/{contact_id}", 'path {"contact_id"} body {"name","email","phone","notes"}', False),
    "contacts.delete": ("DELETE", "/contacts/{contact_id}", 'path {"contact_id"}', True),
    "memory.search": ("GET", "/memory/search", 'query {"q"}', False),
    "memory.add": ("POST", "/memory/items", 'body {"subject","memory_type" (fact|preference|note),"content","source":"telegram"}', False),
    "memory.delete": ("DELETE", "/memory/items/{item_id}", 'path {"item_id"}', True),
    "projects.list": ("GET", "/projects", "no args", False),
    "projects.create": ("POST", "/projects", 'body {"key" short slug,"name","description"}', False),
    "monitors.list": ("GET", "/monitors", "no args", False),
    "monitors.create": ("POST", "/monitors", 'body {"target": "https://...","interval_minutes": 15-1440}', True),
    "monitors.update": ("PATCH", "/monitors/{monitor_id}", 'path {"monitor_id"} body {"enabled","interval_minutes"}', False),
    "monitors.delete": ("DELETE", "/monitors/{monitor_id}", 'path {"monitor_id"}', True),
    "notifications.list": ("GET", "/notifications", "no args", False),
    "approvals.list": ("GET", "/approvals", 'query {"status"}', False),
    "approvals.decide": ("POST", "/approvals/{approval_id}/decision", 'path {"approval_id"} body {"decision": "approve"|"reject","reason"}', True),
    "documents.list": ("GET", "/documents", 'query {"limit"}', False),
    "documents.search": ("GET", "/document-search", 'query {"q","limit"}', False),
    "knowledge.search": ("GET", "/knowledge/search", 'query {"query","limit"}', False),
    "budgets.get": ("GET", "/budgets", "no args", False),
    "skills.list": ("GET", "/skills", "no args", False),
    "skill_templates.list": ("GET", "/skill-templates", "no args", False),
    "skill_templates.run": ("POST", "/skill-templates/{key}/run", 'path {"key"} body {"input"}', True),
    "integrations.list": ("GET", "/integrations", "no args", False),
    "audit.list": ("GET", "/audit/events", 'query {"action","limit"}', False),
    "soc.events": ("GET", "/soc/events", "no args", False),
    "opportunities.list": ("GET", "/opportunities", "no args", False),
    "task_templates.list": ("GET", "/task-templates", "no args", False),
    "conversations.list": ("GET", "/conversations", 'query {"limit"}', False),
    "preferences.get": ("GET", "/users/me/preferences", "no args", False),
    "quiet_hours.get": ("GET", "/notifications/quiet-hours", "no args", False),
    "quiet_hours.set": ("PUT", "/notifications/quiet-hours", 'body {"enabled": bool,"start": "HH:MM","end": "HH:MM","tz": "Asia/Damascus"}', False),
    "notification_prefs.get": ("GET", "/notifications/preferences", "no args", False),
    "preferences.set": ("PUT", "/users/me/preferences", 'body {"key": "pref_lang"|"pref_theme","value": str}', False),
    "agents.catalog": ("GET", "/agents/catalog", "no args", False),
    "usage.get": ("GET", "/usage", "no args (model and request usage)", False),
    "usage.forecast": ("GET", "/usage/forecast", "no args (projected usage)", False),
    "usage.outlook": ("GET", "/usage/outlook", "no args (free-tier headroom)", False),
    "conversations.search": ("GET", "/conversations/search", 'query {"q"}', False),
    "conversations.messages": ("GET", "/conversations/{conversation_id}/messages", 'path {"conversation_id"}', False),
    "contacts.tags": ("GET", "/contacts/tags", "no args", False),
    "documents.get": ("GET", "/documents/{document_id}", 'path {"document_id"}', False),
    "projects.get": ("GET", "/projects/{project_id}", 'path {"project_id"}', False),
    "tasks.timeline": ("GET", "/tasks/{task_id}/timeline", 'path {"task_id" full id from task.list}', False),
    "tasks.tree": ("GET", "/tasks/{task_id}/tree", 'path {"task_id"}', False),
    "tasks.comments": ("GET", "/tasks/{task_id}/comments", 'path {"task_id"}', False),
    "tasks.comment": ("POST", "/tasks/{task_id}/comments", 'path {"task_id"} body {"body": str}', False),
    "tools.list": ("GET", "/tools", "no args (tools agents can use)", False),
    "devices.list": ("GET", "/devices", "no args (paired phones)", False),
    "dead_letter.tasks": ("GET", "/dead-letter/tasks", "no args (tasks that failed for good)", False),
    "notifications.read_all": ("POST", "/notifications/read-all", "no args", False),
    "notifications.read": ("POST", "/notifications/{notification_id}/read", 'path {"notification_id"}', False),
    "skill_runs.list": ("GET", "/skill-runs", "no args", False),
    "skill_quota.get": ("GET", "/skill-quota", "no args", False),
    "soc.incidents": ("GET", "/soc/incidents", "no args", False),
    "soc.assets": ("GET", "/soc/assets", "no args (authorized security monitoring assets)", False),
    "soc.rules": ("GET", "/soc/rules", "no args (detection rules)", False),
    "soc.playbooks": ("GET", "/soc/playbooks", "no args (incident playbooks)", False),
    "agents.definitions": ("GET", "/agents/definitions", 'query {"project_id","status","limit"}', False),
    "agents.definition_resolved": ("GET", "/agents/definitions/{definition_id}/resolved", 'path {"definition_id"} (effective limits)', False),
    "agents.evaluations": ("GET", "/agents/definitions/{definition_id}/evaluations", 'path {"definition_id"}', False),
    "agents.instances": ("GET", "/agents/instances", 'query {"project_id","state","limit"}', False),
    "agents.messages": ("GET", "/agents/messages", 'query {"task_id"} (agent messages for a task)', False),
    "agents.presets": ("GET", "/agents/presets", "no args (role presets)", False),
    "agents.findings": ("GET", "/agents/supervisor/findings", "no args (supervisor findings)", False),
    "automation.get": ("GET", "/control/automation", "no args (is automation paused)", False),
    "documents.tags": ("GET", "/document-tags", "no args (tags with counts)", False),
    "health.ready": ("GET", "/health/ready", "no args (is the platform ready)", False),
    "integrations.providers": ("GET", "/integrations/providers", "no args (supported OAuth providers)", False),
    "knowledge.citations": ("GET", "/knowledge/citations", 'query {"query" required,"document_id","limit"} (passages that answer a question)', False),
    "memory.history": ("GET", "/memory/items/{item_id}/history", 'path {"item_id"} (versions of a memory item)', False),
    "notifications.relevance": ("GET", "/notifications/relevance", "no args (read rate per type)", False),
    "onboarding.get": ("GET", "/onboarding", "no args (setup checklist)", False),
    "skills.get": ("GET", "/skills/{skill_id}", 'path {"skill_id"}', False),
    "skills.history": ("GET", "/skills/{skill_id}/history", 'path {"skill_id"} (published versions)', False),
    "skills.runs": ("GET", "/skills/{skill_id}/runs", 'path {"skill_id"} (run history)', False),
    "skills.versions": ("GET", "/skills/{skill_id}/versions", 'path {"skill_id"}', False),
    "usage.series": ("GET", "/usage/series", "no args (daily and monthly spend)", False),
    "audit.verify": ("GET", "/audit/verify", "no args (checks the audit chain is intact)", False),
    "public.status": ("GET", "/public/status", "no args (service status)", False),
    "me.get": ("GET", "/me", "no args (who I am)", False),
}
TOOLS["api"] = ('{"op": one of the ops below, "path": {...}, "query": {...}, "body": {...}}', False)
from app import brain_catalog as _catalog  # noqa: E402

TOOLS_PROMPT = _catalog.slim_tools_prompt(TOOLS, API_OPS)


def valid(call: dict[str, Any]) -> bool:
    if str(call.get("tool")) not in TOOLS:
        return False
    if call.get("tool") == "api":
        a = call.get("args") if isinstance(call.get("args"), dict) else {}
        return str(a.get("op")) in API_OPS
    return True


def needs_confirm(calls: list[dict[str, Any]]) -> bool:
    for c in calls:
        if TOOLS.get(str(c.get("tool")), ("", False))[1]:
            return True
        if c.get("tool") == "api":
            a = c.get("args") if isinstance(c.get("args"), dict) else {}
            if API_OPS.get(str(a.get("op")), ("", "", "", True))[3]:
                return True
    return False


def describe(calls: list[dict[str, Any]]) -> str:
    """Plain summary of what will run, for the confirm prompt: 'task.delete ref=pay rent', not raw JSON."""
    out = []
    for c in calls:
        args = c.get("args") if isinstance(c.get("args"), dict) else {}
        flat = []
        for k, v in args.items():
            if isinstance(v, dict):
                v = ", ".join(f"{kk}={vv}" for kk, vv in v.items())
            flat.append(f"{k}={str(v)[:60]}")
        out.append(f"{c.get('tool')} " + " ".join(flat)[:140])
    return "; ".join(x.strip() for x in out)


def _body(resp: Any) -> dict[str, Any]:
    try:
        return json.loads(resp.body)["data"]
    except Exception:  # noqa: BLE001
        return {}


_PRIORITY_WORDS = {"urgent": 1, "critical": 1, "highest": 1, "high": 2, "important": 2, "normal": 3, "medium": 3, "mid": 3, "low": 4, "lowest": 5,
                   "عاجل": 1, "مهم": 2, "عالية": 2, "عالي": 2, "عادي": 3, "متوسط": 3, "منخفض": 4, "واطي": 4}


def parse_priority(v: Any, default: int = 3) -> int:
    """Priority 1-5 from whatever the model sent: 2, "2", 2.0, "high", "عاجل". Anything else falls back to the default."""
    if isinstance(v, bool) or v is None:
        return default
    if isinstance(v, (int, float)):
        return max(1, min(5, int(v)))
    t = str(v).strip().lower().lstrip("p")
    if t in _PRIORITY_WORDS:
        return _PRIORITY_WORDS[t]
    try:
        return max(1, min(5, int(float(t))))
    except ValueError:
        return default


def parse_limit(v: Any, default: int, hi: int) -> int:
    """A row limit from a number or numeric text, kept within 1..hi; anything else uses the default."""
    try:
        return max(1, min(hi, int(float(str(v)))))
    except (TypeError, ValueError, OverflowError):
        return default


def clean_text(v: Any, limit: int) -> str:
    """Model-supplied text as a plain string: lists are joined, dicts and None become empty."""
    if isinstance(v, (list, tuple)):
        v = ", ".join(str(x) for x in v)
    elif isinstance(v, (dict, bytes)) or v is None:
        return ""
    return str(v).strip()[:limit]


def like_escape(s: str) -> str:
    """Escape % and _ so a task title containing them is matched literally by LIKE ... ESCAPE '\\'."""
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def friendly_error(exc: Exception) -> str:
    """A short plain reason for an unexpected failure inside a chat tool, never raw SQL or values."""
    name = type(exc).__name__
    if name in ("UniqueViolation", "IntegrityError"):
        return "that already exists or conflicts with something"
    if name == "ValidationError" and hasattr(exc, "errors"):
        try:
            first = exc.errors()[0]  # type: ignore[attr-defined]
            return f"invalid {'.'.join(str(x) for x in first.get('loc', ()))}: {str(first.get('msg'))[:80]}"
        except Exception:  # noqa: BLE001
            return "invalid details"
    if name in ("ValueError", "TypeError"):
        return "one of the details has the wrong type"
    return f"failed ({name})"


def _resolve(ctx: TenantContext, ref: Any) -> tuple[dict[str, Any] | None, str | None]:
    ref = clean_text(ref, 200)
    if ref.lower() in ("last", "latest", "newest", "the last one", "الاخيرة", "الأخيرة", "آخر مهمة"):
        with db_session(tenant_id=ctx.tenant_id) as conn:
            row = conn.execute("SELECT id, title, status FROM tasks WHERE tenant_id = ? ORDER BY created_at DESC LIMIT 1", (ctx.tenant_id,)).fetchone()
        return (dict(row), None) if row else (None, "You have no tasks yet.")
    if len(ref) < 2:
        return None, "Which task? Give me its title or id."
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT id, title, status FROM tasks WHERE tenant_id = ? AND (id LIKE ? ESCAPE '\\' OR LOWER(title) LIKE ? ESCAPE '\\') ORDER BY created_at DESC LIMIT 6",
            (ctx.tenant_id, like_escape(ref.lower()) + "%", "%" + like_escape(ref.lower()) + "%"),
        ).fetchall()]
    if not rows:
        return None, f"I found no task matching '{ref[:60]}'."
    exact = [r for r in rows if r["title"].strip().lower() == ref.lower() or r["id"] == ref]
    if len(exact) == 1:
        return exact[0], None
    if len(rows) > 1:
        return None, "More than one task matches, which one? " + " | ".join(f"{r['id'][:8]} {r['title'][:40]} ({r['status']})" for r in rows[:5])
    return rows[0], None


def run_call(request: Any, ctx: TenantContext, call: dict[str, Any]) -> str:
    from app import tasks_api
    from app.services.planner import build_execution_plan
    from contracts import TaskCancelRequest, TaskCreateRequest, TaskUpdateRequest
    from domain.intent import parse_intent

    tool = str(call.get("tool"))
    args = call.get("args") if isinstance(call.get("args"), dict) else {}
    if tool not in TOOLS:
        return f"{tool}: not allowed"
    try:
        if tool == "api":
            return _api(ctx, args)
        if tool == "task.list":
            status = args.get("status")
            if status and str(status) not in TASK_STATUSES:
                return "task.list: status must be one of " + ", ".join(TASK_STATUSES)
            limit = parse_limit(args.get("limit"), 8, 15)
            with db_session(tenant_id=ctx.tenant_id) as conn:
                q, p = "FROM tasks WHERE tenant_id = ?", [ctx.tenant_id]
                if status:
                    q += " AND status = ?"
                    p.append(str(status)[:30])
                text_q = clean_text(args.get("q"), 80).lower()
                if text_q:
                    q += " AND LOWER(title) LIKE ? ESCAPE '\\'"
                    p.append("%" + like_escape(text_q) + "%")
                order = "priority ASC, created_at DESC" if str(args.get("sort") or "").lower() == "priority" else "created_at DESC"
                total = conn.execute("SELECT COUNT(*) AS n " + q, p).fetchone()["n"]
                rows = conn.execute("SELECT id, title, status, priority " + q + " ORDER BY " + order + " LIMIT ?", p + [limit]).fetchall()
            if not rows:
                return "No tasks."
            lines = [f"- {r['id'][:8]} {r['title'][:60]} [{r['status']}, P{r['priority']}]" for r in rows]
            if total > len(rows):
                lines.append(f"(showing {len(rows)} of {total}, ask for more or filter by status)")
            return "\n".join(lines)
        if tool == "task.get":
            t, err = _resolve(ctx, args.get("ref"))
            if err:
                return err
            with db_session(tenant_id=ctx.tenant_id) as conn:
                r = conn.execute("SELECT title, status, priority, created_at, result, input FROM tasks WHERE id = ?", (t["id"],)).fetchone()
            try:
                inp = json.loads(r["input"]) if isinstance(r["input"], str) else dict(r["input"] or {})
            except ValueError:
                inp = {}
            note = f"\nnotes: {str(inp['notes'])[:300]}" if inp.get("notes") else ""
            return f"{r['title']}\nstatus: {r['status']}, priority {r['priority']}, created {str(r['created_at'])[:16]}{note}\n{str(r['result'] or '')[:600]}"
        if tool == "task.create":
            with db_session(tenant_id=ctx.tenant_id) as conn:
                proj = conn.execute("SELECT id FROM projects WHERE tenant_id = ? ORDER BY created_at LIMIT 1", (ctx.tenant_id,)).fetchone()
            if not proj:
                return "Your account has no project yet."
            if not clean_text(args.get("title"), 300):
                return "What should the task be called?"
            body = TaskCreateRequest(project_id=str(proj["id"]), title=clean_text(args.get("title"), 300), priority=parse_priority(args.get("priority")),
                                     task_type="general" if args.get("run") is True else "todo",
                                     input={"source": "telegram", "notes": clean_text(args.get("notes"), 2000)})
            d = _body(tasks_api._create_task(request, body, None, ctx))
            return f"Task created: {body.title} ({str(d.get('id', ''))[:8]}, {d.get('status')})"
        if tool in ("task.update", "task.complete"):
            t, err = _resolve(ctx, args.get("ref"))
            if err:
                return err
            if tool == "task.complete":
                tasks_api._complete_task(request, t["id"], ctx)
                return f"Marked done: {t['title'][:60]}"
            if not (args.get("title") or args.get("priority") or args.get("notes")):
                return "What should I change on it: the title, the priority or the notes?"
            body = TaskUpdateRequest(title=clean_text(args.get("title"), 300) or None, priority=parse_priority(args.get("priority")) if args.get("priority") else None, notes=clean_text(args.get("notes"), 2000) or None)
            tasks_api._update_task(request, t["id"], body, ctx)
            return f"Updated: {t['title'][:60]}"
        if tool == "task.delete":
            t, err = _resolve(ctx, args.get("ref"))
            if err:
                return err
            tasks_api._delete_task(request, t["id"], ctx)
            return f"Deleted: {t['title'][:60]}"
        if tool in ("task.retry", "task.cancel"):
            t, err = _resolve(ctx, args.get("ref"))
            if err:
                return err
            if tool == "task.retry":
                tasks_api._retry_task(request, t["id"], ctx)
                return f"Retry queued: {t['title'][:60]}"
            tasks_api._cancel_task(request, t["id"], TaskCancelRequest(reason="cancelled from Telegram"), ctx)
            return f"Cancelled: {t['title'][:60]}"
        if tool in _answer_tools.TOOLS:
            return _answer_tools.run(tool, args)
        if tool in ("time.now", "math.calc", "date.diff"):
            return _local_tool(tool, args)
        if tool == "plan.preview":
            parsed = parse_intent(str(args.get("prompt") or "")[:1000])
            plan = build_execution_plan(parsed, scope="telegram", autonomy_level=AutonomyLevel.L1_SUGGEST, remaining_budget=0.0)
            return "Plan preview: " + json.dumps(plan.to_dict(), ensure_ascii=False, default=str)[:900]
    except ApiError as exc:
        return f"{tool}: {str(exc.message if hasattr(exc, 'message') else exc)[:120]}"
    except Exception as exc:  # noqa: BLE001
        return f"{tool}: {friendly_error(exc)}"
    return f"{tool}: not allowed"


def _safe_eval(expr: str) -> Any:
    import ast
    import operator as op

    ops = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.FloorDiv: op.floordiv, ast.Mod: op.mod, ast.Pow: op.pow}

    def ev(n: ast.AST, depth: int = 0) -> Any:
        if depth > 30:
            raise ValueError("too deep")
        if isinstance(n, ast.Expression):
            return ev(n.body, depth + 1)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd, ast.USub)):
            v = ev(n.operand, depth + 1)
            return v if isinstance(n.op, ast.UAdd) else -v
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            left, right = ev(n.left, depth + 1), ev(n.right, depth + 1)
            if isinstance(n.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e9):
                raise ValueError("exponent too large")
            return ops[type(n.op)](left, right)
        raise ValueError("unsupported")

    return ev(ast.parse(expr.strip(), mode="eval"))


def _local_tool(tool: str, args: dict[str, Any]) -> str:
    from datetime import date, datetime
    from zoneinfo import ZoneInfo

    if tool == "time.now":
        try:
            tz = ZoneInfo(__import__("app.brain", fromlist=["x"]).resolve_tz(args.get("tz")))
        except Exception:  # noqa: BLE001
            return "time.now: unknown time zone"
        now = datetime.now(tz)
        return f"{now:%A %Y-%m-%d %H:%M} ({tz.key})"
    if tool == "math.calc":
        from app import brain

        expr = brain.normalize_expr(str(args.get("expr") or ""))
        if not expr or len(expr) > 200:
            return "math.calc: give me an expression up to 200 characters"
        try:
            v = _safe_eval(expr)
        except ZeroDivisionError:
            return "math.calc: division by zero"
        except Exception:  # noqa: BLE001
            return "math.calc: I can only do plain arithmetic"
        return f"{expr.strip()} = {round(v, 10) if isinstance(v, float) else v}"
    from app import brain as _brain

    try:
        a = _brain.parse_date(args.get("from"))
        b = _brain.parse_date(args.get("to"))
    except ValueError as exc:
        return f"date.diff: {exc}"
    return f"{(b - a).days} days from {a} to {b}"


def run_calls(request: Any, ctx: TenantContext, calls: list[dict[str, Any]], source: str) -> str:
    from app import brain

    out = [run_call(request, ctx, c) for c in calls]
    try:
        from app.observability import log_event

        log_event("chat.calls", source=source, tools=[str(c.get("tool"))[:40] for c in calls][:5], outcome=brain.outcome_of(out))
    except Exception:  # noqa: BLE001 - logging must never break the reply
        pass
    with db_session(tenant_id=ctx.tenant_id) as conn:
        record_audit_event(conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="chat.action", resource_type="chat",
                           resource_id=source, outcome=brain.outcome_of(out), correlation_id=ctx.correlation_id, trace_id=ctx.trace_id,
                           metadata={"calls": describe(calls)[:1000]})
    return "\n".join(out)


_LABEL_KEYS = ("name", "title", "subject", "email", "key", "kind", "action", "target", "filename", "model", "id")
_EXTRA_KEYS = ("status", "priority", "role", "created_at", "last_seen_at", "interval_minutes", "enabled")


def format_result(items: Any, limit: int = 1200, max_rows: int = 12) -> str:
    """Short readable text for an API result: one line per list item, not raw JSON cut mid-way."""
    if isinstance(items, list) and items and all(isinstance(x, dict) for x in items):
        lines = []
        for x in items[:max_rows]:
            label = next((str(x[k]) for k in _LABEL_KEYS if x.get(k) not in (None, "")), "item")
            extra = ", ".join(f"{k} {str(x[k])[:19]}" for k in _EXTRA_KEYS if x.get(k) not in (None, "") and k != next((kk for kk in _LABEL_KEYS if x.get(kk) not in (None, "")), ""))
            lines.append(f"- {label[:60]}" + (f" ({extra})" if extra else ""))
        if len(items) > max_rows:
            lines.append(f"(+{len(items) - max_rows} more)")
        return "\n".join(lines)[:limit]
    if isinstance(items, list) and not items:
        return "nothing found"
    text = json.dumps(items, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _api(ctx: TenantContext, args: dict[str, Any]) -> str:
    """Run one catalog operation against this same app as the owner. Anything not in API_OPS is refused."""
    import re
    from urllib.parse import quote

    from starlette.testclient import TestClient

    from app.main import app
    from app.security import create_access_token

    op = API_OPS.get(str(args.get("op")))
    if not op:
        return f"{str(args.get('op'))[:40]}: not available in chat"
    method, path, _hint, _c = op
    pp = args.get("path") if isinstance(args.get("path"), dict) else {}
    from app import brain as _b

    miss = _b.missing_path_params(path, pp)
    if miss:
        return f"Which one? I need the {miss[0]}. Use the list first to find it."
    for k in re.findall(r"{(\w+)}", path):
        v = str(pp.get(k) or "")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", v):
            return f"Which one? I need the {k}. Use the list first to find it."
        path = path.replace("{" + k + "}", quote(v))
    query = {str(k)[:30]: str(v)[:200] for k, v in (args.get("query") or {}).items()} if isinstance(args.get("query"), dict) else {}
    body = args.get("body") if isinstance(args.get("body"), dict) else None
    with db_session() as conn:
        conn.set_user_context(ctx.user_id)
        u = conn.execute("SELECT token_version FROM users WHERE id = ?", (ctx.user_id,)).fetchone()
    token = create_access_token({"sub": ctx.user_id, "tenant_id": ctx.tenant_id, "role": ctx.role.value, "ver": int((u and u["token_version"]) or 0), "tier": ctx.access_tier}, ttl_seconds=60)
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.request(method, "/api/v1" + path, params=query, json=body if method in ("POST", "PATCH", "PUT") else None, headers={"Authorization": f"Bearer {token}"})
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.status_code >= 400:
        err = (j.get("error") or {}) if isinstance(j, dict) else {}
        return f"{args.get('op')}: {r.status_code} {str(err.get('message') or '')[:160]}"
    data = j.get("data") if isinstance(j, dict) else None
    items = data.get("items") if isinstance(data, dict) and isinstance(data.get("items"), list) else data
    return f"{args.get('op')} ok: {format_result(items)}"
