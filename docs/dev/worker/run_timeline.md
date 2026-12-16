# Agent Run Timeline (`worker/run_timeline.py`)

Builds one ordered, human-readable event list for a single agent task, merging the task lifecycle, its audit trail, and its approval requests into one timeline. This is the F10 run timeline. Source: `apps/worker/worker/run_timeline.py` (base `64bee44`).

## What it does

The module has one public function and one private helper:

- `build_run_timeline(conn, *, tenant_id, task_id)` — returns a `dict` for the task, or `None` when no task with that `id` exists for that `tenant_id` (including a task that belongs to another tenant).
- `_ts(value)` — converts a `datetime` to ISO text (`value.isoformat()`), so timestamps sort consistently and serialize to JSON on both PostgreSQL (datetimes) and SQLite (text). The file header notes this is what makes ordering and JSON "PG-safe".

`build_run_timeline` returns:

```python
{"task_id": task_id, "status": task["status"], "cost_usd": float(task["cost_usd"] or 0), "events": events}
```

Events are assembled in this order, then sorted by `(str(event["at"]), event["kind"])`:

| Kind | Label | Detail | Source row |
| --- | --- | --- | --- |
| `task` | `created` | task `title` | `tasks.created_at` |
| `task` | `started` | `attempt {attempt_count}` | `tasks.started_at`, only if set |
| `audit` | the audit `action` (e.g. `task.step`) | the audit `outcome` | one event per matching `audit_events` row; `meta` is the row's `metadata` parsed with `parse_json_field` (default `{}`) |
| `approval` | `approval requested: {action_type}` | `pending` | one event per matching `approval_requests` row, stamped with `created_at` |
| `approval` | `approval {status}` (e.g. `approval approved`) | the `action_type` | a second event per request, only when `decided_at` is set, stamped with `decided_at` |
| `task` | the task `status` (e.g. `completed`) | `error_detail` or `""` | `tasks.completed_at`, only if set |

## Entry points

- `build_run_timeline(conn, tenant_id, task_id)` is the only entry point. It takes an open `DBConnection` (from `app.db`) and keyword-only `tenant_id` and `task_id`.
- There is no CLI, no `__main__` block, and no HTTP route in this module. Import path is `worker.run_timeline` (the worker image sets `PYTHONPATH` to include `/app/apps/worker` — see `infra/containers/Dockerfile.worker`).

## What calls it

Nothing in production. The file's own header comment says so:

> `#NOTE (2026-12 audit): no production caller yet.`

Checked at base `64bee44`: no file under `apps/worker/worker/` (all 15 `.py` files), no file under `apps/api/` (all 94 `.py` files), and no file under `packages/` (all 13 `.py` files) imports `build_run_timeline` or mentions `run_timeline`. The only callers are the two unit tests:

- `tests/unit/test_run_timeline_f10.py` — `from worker.run_timeline import build_run_timeline`; inserts a task, an approval request and an audit event into a temporary SQLite database and checks the event labels are `["created", "started", "approval requested: external_notify", "approval approved", "completed"]`, that timestamps are sorted, and that an unknown or foreign-tenant task returns `None`.
- `tests/unit/test_run_timeline_pg_safe.py` — same import, with a fake connection returning `datetime` rows; checks the result is JSON-serializable, all timestamps are strings, they are sorted, and the last event is `completed`.

Do not confuse this module with the API's task timeline endpoint: `GET /api/v1/tasks/{task_id}/timeline` (`task_timeline` in `apps/api/app/task_collab_api.py`, P07) builds its own response straight from `audit_events` and does **not** call `build_run_timeline`. `soc_agent.py` also builds its own unrelated `timeline` list for SOC incidents.

## What it reads and writes

Reads only — the module executes no `INSERT`, `UPDATE`, or `DELETE`.

| Table | Columns read | Filter |
| --- | --- | --- |
| `tasks` | `*` (uses `created_at`, `started_at`, `attempt_count`, `completed_at`, `status`, `error_detail`, `title`, `cost_usd`) | `id = ? AND tenant_id = ?` |
| `audit_events` | `action`, `outcome`, `occurred_at`, `metadata` | `tenant_id = ? AND resource_id = ?` |
| `approval_requests` | `action_type`, `status`, `created_at`, `decided_at` | `tenant_id = ? AND task_id = ?` |

Imports: `DBConnection` from `app.db`, `parse_json_field` from `app.helpers`. The audit and approval queries have no `ORDER BY`; ordering happens in Python via the final `events.sort(...)`.

## Is it active in production?

No — not as of base `64bee44`:

- It has no production caller (see above); it is exercised only by the two unit tests.
- `render.yaml` at the platform root defines no worker service — only the `AI-Platform` static web service, the `a30-ai-platform-api` Docker service, the `a30-ai-platform-redis` key-value store, and the `a30-ai-platform-db` database. The word `worker` appears there only inside the CSP header (`worker-src 'self' blob:`), which is a browser directive, not a service.
- A worker image does exist: `infra/containers/Dockerfile.worker` runs `CMD ["python", "-m", "worker.main"]`, and `worker/main.py` ends with `if __name__ == "__main__": run_forever()`. But nothing in `render.yaml` references that Dockerfile, and `main.py` does not import `run_timeline`. Whether the worker container runs anywhere outside Render is **not verified**.
