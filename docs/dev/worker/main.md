# Worker entrypoint (`apps/worker/worker/main.py`)

The background worker: claims pending tasks per tenant, executes their
plans, delivers results to chat, dispatches outbox events, and runs the
periodic maintenance sweeps. One file, 1053 lines. Verified against main
`0ac4617a` (2026-12-05). Companion pages: [queue.md](queue.md) (the Redis
queue it claims through), [agents.md](agents.md), [stale_recovery.md](stale_recovery.md).

## Startup and the main loop

`run_forever` (`worker/main.py:984`) is the process entry (also
`__main__`, `worker/main.py:1052`). It validates security config, runs
`init_db()`, opens a `RedisTaskQueue`, logs `worker.started`, then loops:

1. Periodic sweeps, each due immediately on the first pass and then on
   its own interval (`worker/main.py:1005-1027`): Gmail token maintenance
   (21600 s), conversation retention (21600 s), credential sweep
   (86400 s), budget warnings (3600 s), supervisor scan (off unless
   `A30_SUPERVISOR_SCAN_ENABLED`, 300 s), monitors (off unless
   `A30_MONITORS_ENABLED`, 900 s). Each runs through a `*_safely`
   wrapper (`worker/main.py:857-968`) that catches and logs instead of
   killing the loop. See
   [gmail_token_maintenance.md](../services/gmail_token_maintenance.md)
   and [credential_sweep.md](../services/credential_sweep.md).
2. `q.record_worker_heartbeat()` when the queue supports it
   (`worker/main.py:1028`).
3. One work pass: `process_pending_tasks(queue=q)`,
   `dispatch_outbox_events(queue=q, require_broker=settings.is_production)`,
   `check_stale_agent_heartbeats()` (`worker/main.py:1032-1034`). A
   `worker.heartbeat` event is logged when work happened or every 60 s.
4. Any exception in the pass is logged as `worker.loop_failed` and the
   loop continues (`worker/main.py:1043-1049`).
5. Adaptive sleep: `next_poll_delay` (`worker/main.py:974`) keeps the
   current delay while there was work and doubles it when idle, clamped
   to `WORKER_IDLE_MIN_SECONDS`/`WORKER_IDLE_MAX_SECONDS` (5/60 s
   defaults, `worker/main.py:970-971`); the base is
   `settings.worker_poll_interval` (`WORKER_POLL_INTERVAL_SECONDS`, 2 s).

The module prepends `apps/api` and the `packages/*` directories to
`sys.path` (`worker/main.py:12-17`), so it imports the API's `app.*`
modules in place rather than duplicating them.

## Task execution (`process_pending_tasks`, `worker/main.py:194`)

Per pass, per active tenant (`_active_tenant_ids`, `worker/main.py:35`):

1. `reclaim_expired_locks` (`worker/main.py:45`) returns leased-but-dead
   tasks to pending.
2. Blocked tasks whose dependencies all completed go back to pending and
   are enqueued (`worker/main.py:225-238`).
3. `_claim_task_ids` (`worker/main.py:96`) claims up to 10 pending tasks
   with a 60 s lease, committing the lease immediately so API-side
   cancellation is never blocked.
4. Each claimed task is checked for cancellation/timeout
   (`_is_cancelled_or_timed_out`, `worker/main.py:155`), planned or
   replanned (`services.planner`), authorized per step
   (`policies.authorize_action`), budget-checked
   (`check_budget_before_execution` / `record_actual_usage`), executed
   through the tool gateway, and recorded.
5. Failures go through `_handle_task_failure` (`worker/main.py:613`) and
   `_deliver_task_failure_to_chat` (`worker/main.py:666`); successes are
   delivered by `_deliver_task_result_to_chat` (`worker/main.py:722`),
   with `_insert_task_notification` (`worker/main.py:700`) for the inbox.

A misconfigured model router (for example a missing API key in
production) logs `worker.model_router_config_failed` once per process and
skips the pass instead of crashing every poll (`worker/main.py:205-213`).

## Outbox and agent liveness

`dispatch_outbox_events` (`worker/main.py:782`) publishes queued outbox
events to the Redis stream; with `require_broker=True` (production) a
missing broker is an error rather than a silent drop.
`check_stale_agent_heartbeats` (`worker/main.py:832`) marks agent
instances whose heartbeat is older than `AGENT_HEARTBEAT_STALE_SECONDS`
(90 s) as stale.

## What calls it

`Dockerfile.worker` / the Render worker service run
`python -m worker.main` (the `__main__` guard calls `run_forever`). On
Render the same process tree is started by
`apps/api/render_entrypoint.py` unless `A30_WORKER_DISABLED` or
`A30_MAINTENANCE_MODE` is set.
