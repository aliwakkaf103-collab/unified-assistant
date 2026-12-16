# Stale-agent recovery (`worker/stale_recovery.py`)

Developer page for `apps/worker/worker/stale_recovery.py` (F04), read at base
commit `64bee44`. The module plans and applies state moves for agent
instances whose heartbeat has gone stale. It is a small, pure planning +
conditional-write helper: it reads `agent_instances`, and it writes only
`state` and `updated_at` on that same table. It emits no outbox events and
no audit events of its own.

## What it does

An agent instance is "stale" when its `last_heartbeat_at` is older than a
threshold. The module moves stale agents one step down the domain state
machine, and only one step:

| Current state | Heartbeat age | Move | Why only this far |
|---|---|---|---|
| `running` | older than `stale_after_seconds` (default 90 s) | `running` → `degraded` | First warning step. |
| `degraded` | older than `fail_after_seconds` (default 600 s) | `degraded` → `stopping` | `degraded` cannot jump straight to `failed` (see below). |

Every planned move is checked with `validate_agent_transition()` from
`packages/domain/domain/__init__.py` before it is written. The domain table
there allows `DEGRADED → {RUNNING, QUARANTINED, STOPPING}` and
`STOPPING → {STOPPED, FAILED}` — so `degraded → failed` is **not** a legal
move, and the code goes to `stopping` instead. The module's own docstring
says "long-degraded go to failed (re-queueable)"; that is imprecise — see
Review notes. A `failed` agent is re-queueable in the domain table
(`FAILED → {QUEUED, STOPPED}`), but reaching `failed` needs a later
`stopping → failed` step that this module does not perform.

Rows are skipped, not moved, when `last_heartbeat_at` is missing or
unparseable, and when the planned move fails the transition check.

## Entry points

All in `apps/worker/worker/stale_recovery.py` (66 lines):

- `plan_recovery(conn, *, tenant_id, stale_after_seconds=90, fail_after_seconds=600, now=None)` — read-only. Selects `id, state, last_heartbeat_at` from `agent_instances` for the tenant where `state IN ('running', 'degraded')`, computes each row's heartbeat age against `now` (defaults to `datetime.now(timezone.utc)`), and returns a list of `{"id", "from", "to"}` dicts. It writes nothing.
- `apply_recovery(conn, *, tenant_id, **kw)` — plans with `plan_recovery()` (extra keyword arguments are passed through, so the thresholds and `now` can be overridden), then applies each move with a conditional `UPDATE agent_instances SET state = ?, updated_at = ? WHERE id = ? AND tenant_id = ? AND state = ?`. The `state = ?` guard means an agent that heartbeated or changed state between planning and writing is **not** reported as moved: the update matches 0 rows (`rowcount == 0`) and the move is dropped from the returned list. The timestamp written is `utc_now()` from `app.helpers`. Returns only the moves that actually landed, so a re-run after a successful apply returns `[]` (idempotent).
- `_parse(ts)` — internal helper. Parses a heartbeat timestamp (a `datetime`, or an ISO string with a `Z` suffix) into an aware UTC `datetime`; returns `None` for `None` or an unparseable value, which makes `plan_recovery()` skip that row.

Imports: `DBConnection` from `app.db`, `utc_now` from `app.helpers`,
`AgentState` and `validate_agent_transition` from `domain`.

## What calls it

**Nothing in production code.** A grep of all 16 files under
`apps/worker/worker/` at base `64bee44` finds no reference to
`stale_recovery`, `plan_recovery`, or `apply_recovery` outside the module
itself. The only callers are the two unit tests:

- `tests/unit/test_stale_recovery_f04.py` — plans and applies against a
  real SQLite database: a `running` agent with a 5-minute-old heartbeat
  becomes `degraded`; a `running` agent with a 10-second-old heartbeat
  stays `running`; a `degraded` agent with a 60-minute-old heartbeat
  becomes `stopping`; a `degraded` agent with a 2-minute-old heartbeat
  stays `degraded`; a second `apply_recovery()` returns `[]`.
- `tests/unit/test_stale_recovery_applied_only.py` — a fake connection
  whose update matches 0 rows proves a lost race is not reported as a
  move; with `rowcount` 1 the same move is reported.

A repo-wide content search was not possible without cloning the repo, so
callers outside `apps/worker/` are **not verified** — see Review notes.

## What it reads and writes

Reads:

- `agent_instances` — `id`, `state`, `last_heartbeat_at`, filtered by
  `tenant_id` and `state IN ('running', 'degraded')`.

Writes:

- `agent_instances` — `state` and `updated_at` only, on the rows it moves,
  guarded by the row's previous state (see `apply_recovery()` above).
  It does not touch any other table, and it does not write outbox or
  audit events.

Whether the connection commits after `apply_recovery()` is **not verified**:
the module itself never calls commit; that is up to the caller's
connection/session handling.

## Is it active in production?

**No — not at base `64bee44`, as far as the code shows.** The live worker
loop does stale-heartbeat handling itself, in a separate implementation:

- `apps/worker/worker/main.py`, `run_forever()` (line 984) calls
  `check_stale_agent_heartbeats()` (line 832) on every loop iteration
  (call site line 1030) and logs the count as `stale_agents_marked`.
- `check_stale_agent_heartbeats()` only marks `running` → `degraded`,
  using `settings.heartbeat_stale_seconds` (default 90, from env
  `AGENT_HEARTBEAT_STALE_SECONDS`, `apps/api/app/config.py:29`). It never
  moves `degraded` → `stopping`, and it never imports `stale_recovery`.
- `render.yaml` at the platform root defines no worker service at all —
  only the static web site, the `a30-ai-platform-api` Docker service, the
  Redis key-value store, and the Postgres database. A worker image exists
  (`infra/containers/Dockerfile.worker`, `CMD ["python", "-m",
  "worker.main"]`), but how — or whether — it is deployed is **not
  verified** from `render.yaml`.

So at this base, `stale_recovery.py` is tested library code with no live
caller: the production worker's stale handling is the narrower inline
version in `main.py`, which has no degraded-to-stopping step. Wiring
`apply_recovery()` into the worker loop (or replacing
`check_stale_agent_heartbeats()` with it) is an open decision for the lead,
not something this page assumes.
