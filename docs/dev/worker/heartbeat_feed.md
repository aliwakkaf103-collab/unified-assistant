# Worker heartbeat feed

Developer page for `apps/worker/worker/heartbeat_feed.py` (F03 worker heartbeat
dashboard feed). Base commit `64bee44`.

## What it does

`build_heartbeat_feed()` builds a per-tenant, per-agent liveness snapshot for a
dashboard: one row per agent instance with a `healthy` / `stale` / `never` /
`idle` status, plus a summary count of each status. It only reads; it never
writes. Source: `apps/worker/worker/heartbeat_feed.py`.

```python
build_heartbeat_feed(conn, *, tenant_id, stale_after_seconds=90, now=None)
```

Returns a JSON-safe dict:

```python
{
    "tenant_id": tenant_id,
    "generated_at": "<now as ISO-8601, Z suffix>",
    "summary": {"healthy": 0, "stale": 0, "never": 0, "idle": 0},
    "agents": [
        {"id": str, "state": str, "heartbeat_age_seconds": int | None, "status": str},
        ...
    ],
}
```

## Entry points

| Function | What it does |
| --- | --- |
| `build_heartbeat_feed(conn, *, tenant_id, stale_after_seconds=90, now=None)` | The only public entry point. Queries `agent_instances` for the tenant, classifies each row, returns the dict above. |
| `_parse(ts)` | Private helper. Parses a heartbeat timestamp (ISO string with `Z`, naive or aware `datetime`, or `None`) into an aware UTC `datetime`; returns `None` for `None` or an unparsable value. |

Classification, in order, per row (source: `build_heartbeat_feed()`):

1. `state` not in `("running", "waiting", "degraded", "starting")` → `idle`.
2. No heartbeat timestamp (`last_heartbeat_at` is `NULL` / unparsable) → `never`.
3. Heartbeat age in seconds greater than `stale_after_seconds` (default 90) → `stale`.
4. Otherwise → `healthy`.

`heartbeat_age_seconds` is `None` when there is no heartbeat, otherwise the
whole seconds since the last heartbeat, clamped at 0. `id` and `state` are
coerced to `str`, so Postgres UUID ids and `datetime` heartbeats stay JSON-safe
without a custom encoder (see `tests/unit/test_heartbeat_feed_str_ids.py`).

The module also imports `is_past` from `app.helpers` and re-exports it for
callers (`# noqa: F401 (re-exported style helper for callers)`); nothing inside
this module calls `is_past`. `is_past` itself is defined in
`apps/api/app/helpers.py`.

## What it reads and writes

- **Reads:** one query against `agent_instances` via the passed-in
  `DBConnection` (`app.db.DBConnection`):
  `SELECT id, state, last_heartbeat_at FROM agent_instances WHERE tenant_id = ?
  ORDER BY created_at, id`. Tenant-scoped; a tenant with no rows gets an empty
  `agents` list.
- **Writes:** none. No `INSERT`, `UPDATE`, or `DELETE` in the module.

## What calls it

**Nothing in production.** The module header says so directly (2026-12 audit
note): "no production caller yet."

Checked at base `64bee44`, no import of `heartbeat_feed` /
`build_heartbeat_feed` found in:

- all files under `apps/worker/worker/` (including `main.py`, `queue.py`,
  `stale_recovery.py`);
- `apps/api/app/main.py` and every other file under `apps/api/app/`, including
  `apps/api/app/services/`.

The only callers are the two unit tests:

- `tests/unit/test_heartbeat_feed_f03.py` — classification of all four
  statuses (`healthy` / `stale` / `never` / `idle`), summary counts, and
  tenant scoping (unknown tenant → empty list).
- `tests/unit/test_heartbeat_feed_str_ids.py` — UUID ids and `datetime`
  heartbeats become JSON-safe strings; the whole result serialises with plain
  `json.dumps()`.

## Is it active in production?

**No — the feed itself is not active in production.** It ships in the repo but
has no production caller, so `build_heartbeat_feed()` never runs outside the
tests above. Do not confuse it with the two heartbeat mechanisms that *are*
live:

- The **worker loop** is live: `apps/api/render_entrypoint.py` starts it as a
  background subprocess (`python -m worker.main`, lines 75–76) and restarts it
  if it exits (lines 110–113). `render.yaml` defines no separate worker
  service — the worker runs inside the `a30-ai-platform-api` container, not as
  its own Render service.
- The **worker liveness heartbeat** is live and separate: the worker loop calls
  `RedisTaskQueue.record_worker_heartbeat()` (`apps/worker/worker/queue.py`),
  which writes `ai:worker:heartbeat` to Redis; the API reads it back in
  `worker_heartbeat_age_seconds()` (`apps/api/app/readiness.py`) for
  `/readyz`. That is the worker process's own heartbeat, not per-agent rows.

## Related modules (not the same thing)

- `apps/worker/worker/main.py` — `check_stale_agent_heartbeats()`: the live
  stale-agent check in the worker loop. It marks `running` agents whose
  `last_heartbeat_at` is older than `settings.heartbeat_stale_seconds` as
  `degraded` (conditional `UPDATE`, skipped if the agent heartbeated since the
  `SELECT`). It does not call `build_heartbeat_feed()`.
- `apps/worker/worker/stale_recovery.py` (F04) — `plan_recovery()` /
  `apply_recovery()`: plans and applies state moves (`running` → `degraded`,
  `degraded` → `stopping`) for stale agents, validated against the domain
  transition table. It has its own copy of `_parse()` with the same logic.
- `apps/api/app/main.py` — `list_agent_instances()` (around line 2484): the
  API endpoint that lists `agent_instances` rows for a tenant. It does not use
  this feed.
