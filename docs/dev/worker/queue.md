# Worker queue (`apps/worker/worker/queue.py`)

The Redis-backed queue the background worker uses for task ordering,
dead-lettering, deduplication, and the outbox event stream. One file,
145 lines, at base commit `64bee44`. It talks to Redis only — it never
touches Postgres itself; the task rows live in the database and are
claimed by `apps/worker/worker/main.py`.

## What it does

`queue.py` provides a tenant-isolated priority queue on top of Redis,
plus a dead-letter queue (DLQ), a deduplication guard, an event stream,
and a liveness heartbeat. Every method is best-effort: when Redis is
unavailable or the `redis` package is missing, methods return `False`
or `None` and log the failure instead of raising. The one exception is
`compute_backoff_seconds`, which is pure arithmetic and always returns
a number.

## Entry points

All entry points live in `apps/worker/worker/queue.py`.

| Function / method | What it does |
|---|---|
| `compute_backoff_seconds(attempt, *, base=2.0, cap=120.0)` | Exponential backoff for retries: `base * 2 ** (attempt - 1)`, capped at 120 s, plus up to 25% jitter (max 1 s). The exponent is clamped so a huge attempt count cannot raise `OverflowError`. |
| `RedisTaskQueue.__init__(redis_url=None, client=None)` | Picks the Redis URL from the argument, `REDIS_URL`, or `settings.redis_url` (`apps/api/app/config.py`). Accepts an injected client (used by tests). |
| `RedisTaskQueue._get_client()` | Lazily builds a `redis.Redis` client (`decode_responses=True`, 1.5 s socket timeout). Returns `None` when the `redis` package is absent or the connection fails. |
| `RedisTaskQueue.is_available()` | `True` when a `PING` succeeds. Used by `dispatch_outbox_events` to decide whether the broker is up. |
| `RedisTaskQueue.record_worker_heartbeat()` | S29: writes the current Unix time to `ai:worker:heartbeat` with a 3600 s expiry. This is the liveness stamp the API readiness probe reads. Best effort, never raises. |
| `RedisTaskQueue.enqueue_task(*, tenant_id, task_id, priority=3)` | Adds a task to the tenant's priority queue. Sets a dedup key (`ai:dedup:{tenant}:{task}`, 3600 s, `NX`); if the key already exists the call returns `True` without queueing again. Score is `priority * 1e12 + time.time()`, so lower priority numbers sort first. Also adds the tenant to `ai:queue:tenants`. |
| `RedisTaskQueue.dequeue_task(tenant_id)` | Pops the lowest-score task (`ZPOPMIN`) from the tenant queue and deletes its dedup key. Returns the task id, or `None` when the queue is empty or Redis is down. |
| `RedisTaskQueue.push_dlq(*, tenant_id, task_id, reason, payload=None)` | Appends a JSON entry (`task_id`, `reason`, `payload`, `ts`) to the tenant DLQ list. |
| `RedisTaskQueue.list_dlq(*, tenant_id, limit=100)` | S33: returns the newest DLQ entries first (limit clamped to 1–500). Unparseable entries come back as `{"task_id": None, "reason": "unparseable_entry"}`. Returns `None` when Redis is unavailable. |
| `RedisTaskQueue.publish_event(*, tenant_id, event_type, payload_json)` | Appends to the tenant event stream with `XADD`, capped at ~10,000 entries. |

## Redis keys

| Key | Type | Written / read by |
|---|---|---|
| `ai:queue:{tenant}:tasks` | Sorted set, score = `priority * 1e12 + time.time()` | `enqueue_task` writes, `dequeue_task` pops |
| `ai:dedup:{tenant}:{task}` | String, 3600 s TTL, set `NX` | `enqueue_task` sets, `dequeue_task` deletes |
| `ai:queue:tenants` | Set of tenant ids | `enqueue_task` adds |
| `ai:dlq:{tenant}:tasks` | List of JSON entries | `push_dlq` appends, `list_dlq` reads |
| `ai:events:{tenant}` | Stream, maxlen ~10,000 | `publish_event` appends |
| `ai:worker:heartbeat` | String (Unix time), 3600 s TTL | `record_worker_heartbeat` writes; `apps/api/app/readiness.py` (`worker_heartbeat_age_seconds`) reads |

## What calls it

The only production caller inside `apps/worker/` is `apps/worker/worker/main.py`
(`from worker.queue import RedisTaskQueue, compute_backoff_seconds`, line 32).
No other module under `apps/worker/worker/` imports it (checked at base
`64bee44`: `agents.py`, `approval_timeout.py`, `catalog_validation.py`,
`cost_attribution.py`, `documents.py`, `gateway_allowlist_review.py`,
`heartbeat_feed.py`, `run_timeline.py`, `sandbox_limits_audit.py`,
`skill_foundry.py`, `skill_sandbox.py`, `soc_agent.py`, `stale_recovery.py`).

| Caller | Call | Purpose |
|---|---|---|
| `main.py`, `run_forever()` | `RedisTaskQueue()` once at startup; `record_worker_heartbeat()` every loop pass; `process_pending_tasks(queue=q)`; `dispatch_outbox_events(queue=q, require_broker=settings.is_production)` | The worker loop. `run_forever()` is the entry point: `python -m worker.main`. |
| `main.py`, `process_pending_tasks()` | `q.enqueue_task(...)` (line 237) | Re-queues a task whose dependencies all completed, after flipping its status from `blocked` to `pending`. This is the only `enqueue_task` call in the worker. Task claiming itself reads Postgres (`_claim_task_ids`), not this queue. |
| `main.py`, `reclaim_expired_locks()` | `q.push_dlq(..., reason="max_attempts_exceeded_after_lock_expiry")` (line 75) | Dead-letters a task whose lock expired after its attempts ran out. |
| `main.py`, `_handle_task_failure()` | `q.push_dlq(...)` (line 633) and `compute_backoff_seconds(attempts)` | On the final failed attempt the task is marked `failed` in Postgres and pushed to the DLQ; on earlier attempts the task is set to `retrying` with `next_retry_at` from the backoff. |
| `main.py`, `dispatch_outbox_events()` | `q.is_available()`; `q.publish_event(...)`; `compute_backoff_seconds(attempts)` | Drains `outbox_events` rows from Postgres into the Redis event stream. When the broker is down and the worker is not in production, events are marked published locally instead; in production a failed publish is retried with backoff and never dropped. |
| `apps/api/app/dead_letter_api.py`, `register_dead_letter()` | `RedisTaskQueue().list_dlq(...)` | Serves `GET /api/v1/dead-letter/tasks` (read-only; registered in `apps/api/app/main.py`, line 5197). Returns `dlq_available: false` with an empty list when Redis is unreachable, rather than faking an empty DLQ. |
| `apps/api/app/readiness.py`, `worker_heartbeat_age_seconds()` | Reads `ai:worker:heartbeat` directly with its own short-timeout Redis client | Feeds `worker_heartbeat_age_seconds` into `GET /api/v1/readyz`. A missing worker only adds `"worker"` to the `degraded` list — it never fails readiness. |

## What it reads and writes

- **Reads:** `REDIS_URL` (environment), falling back to `settings.redis_url`
  (`apps/api/app/config.py:23`, default `redis://redis:6379/0`). On Render,
  `render.yaml` wires `REDIS_URL` from the `a30-ai-platform-redis` key-value
  service into the API service.
- **Writes:** the six Redis keys listed above, and only those.
- **Observability:** failures are reported with `log_event` and counted with
  `metrics.inc` (`queue.enqueued`, `queue.dequeued`, `queue.dlq`,
  `queue.redis_errors`, `outbox.published`, `outbox.publish_errors`,
  `outbox.retry_scheduled`) from `app.observability`.
- **Reads nothing from Postgres, the filesystem, or any HTTP API.**

## Is it active in production?

Partly — and the gap matters.

- The Redis service itself is deployed on Render: `render.yaml` defines the
  `a30-ai-platform-redis` key-value service (free plan, `noeviction`,
  no persistence) and passes its connection string to the API as `REDIS_URL`.
  The API therefore can read the worker heartbeat and the DLQ.
- **No worker service is defined in `render.yaml`.** The Render deployment
  has only two services: the static web site and the `a30-ai-platform-api`
  Docker service. Nothing in `render.yaml` starts `python -m worker.main`,
  so on Render the queue is written to only if a worker runs somewhere else.
  Whether a worker process runs anywhere in production is **not verified**.
- The worker does have a production path outside Render: `infra/containers/Dockerfile.worker`
  (`CMD ["python", "-m", "worker.main"]`) and the `worker` service in
  `infra/containers/docker-compose.prod.yml` (restart `unless-stopped`,
  depends on migrations and a healthy Redis, `REDIS_URL` required). That
  compose setup is how the worker is meant to run; it is not part of the
  Render deployment.
- Consequence visible in the live API: `/api/v1/readyz` reports
  `worker_heartbeat_age_seconds` as `null` and lists `"worker"` under
  `degraded` whenever no worker has stamped the heartbeat recently
  (`apps/api/app/main.py`, `_readiness_check`). That is informational only.

## Notes and open questions

- `dequeue_task` is defined but has no caller in any file checked
  (`apps/worker/worker/main.py`, the other worker modules, `apps/api/app/main.py`,
  `readiness.py`, `dead_letter_api.py`). Task execution does not pop from
  this queue — it claims rows from Postgres. Either the Redis queue is a
  leftover from an earlier design, or a consumer was never built. Worth a
  lead decision: wire a consumer to it, or remove it.
- `enqueue_task` is only used for unblocking dependency-freed tasks; normal
  task creation (API side) does not enqueue into Redis. **Not verified:**
  whether any API code path outside the files checked calls `enqueue_task`
  (the GitHub code search API needs authentication, so no full-repo caller
  search was possible).
- The DLQ has no retention or trimming: `push_dlq` appends with no max
  length, and nothing in this module deletes old entries. With the free
  Redis `noeviction` policy, an unbounded DLQ can eventually fill the
  instance. **Not verified:** whether any cleanup job trims it.
- Dedup keys and the heartbeat both expire after 3600 s; a task queued
  longer than an hour could be enqueued twice.
- Tests exercise the queue through a fake client: `tests/unit/test_worker_task_failure_path.py`
  and `tests/unit/test_worker_concurrency_p2.py` construct
  `RedisTaskQueue(client=fake)`. No test file is dedicated to `queue.py`
  itself. **Not verified:** whether the backoff math or the DLQ round-trip
  has direct unit coverage.
