# SOC Agent — `apps/worker/worker/soc_agent.py`

Developer page for the defensive SOC helper (P8). Base commit `64bee44`.
Source read in full at that base; every claim below is checked against the
code unless it is marked **not verified**.

## What it does

`soc_agent.py` is a small library module, not a service and not a background
job. It has no `main()`, no CLI, and no loop. It does two things for
**already-authorized assets only**:

1. **Ingest and normalize a security event** — classify it with a fixed
   keyword rule into a severity and a MITRE ATT&CK tactic/technique, and
   store it.
2. **Correlate an incident from stored events** — build an evidence-backed
   incident (newest 50 events for one asset, shown oldest-first) with a
   timeline, a response plan, and an Arabic executive brief.

It never acts on its own: it proposes response actions, it does not execute
them. There is no function in this file that revokes a session, rotates a
secret, disables an account, or isolates a device.

## Entry points

All functions take a `DBConnection` (`conn`) as the first argument and are
keyword-only for the rest. All are tenant-scoped (`tenant_id`).

| Function | What it does |
| --- | --- |
| `assert_asset_authorized(conn, *, tenant_id, asset_id)` | Gate every other function. Reads one row from `authorized_assets` for this tenant. Raises `AssetAuthorizationError` (a `PermissionError`) when the asset is not registered, its `status` is not `active`, its `authorization_proof` is empty, or its `authorized_until` has passed. On expiry it first writes `status = 'expired'` and commits that update, then raises. Returns the asset row as a dict. |
| `classify_event_mitre(event_type, raw_summary)` | Pure keyword classifier on the lower-cased `"event_type raw_summary"` text. Returns `(severity, tactic, technique)`. See the rules table below. |
| `ingest_security_event(conn, *, tenant_id, asset_id, source, event_type, raw_summary, occurred_at=None, user_id=None, session_id=None)` | Calls `assert_asset_authorized`, classifies the event, inserts one row into `security_events` (with `normalized_json`), and returns `{"id", "severity", "mitre_tactic", "mitre_technique", "occurred_at"}`. It does not commit itself; the caller commits (see below). |
| `correlate_incident(conn, *, tenant_id, asset_id, title)` | Calls `assert_asset_authorized`, reads the newest 50 rows from `security_events` for the asset (oldest-first for the timeline), raises `ValueError("No verified security events found to build an evidence-backed incident")` when there are none, takes the maximum severity across the events, and inserts one row into `security_incidents` with `status='triaged'`. Then records one audit event (`soc.incident_correlated`) via `record_audit_event` and returns the incident (`id`, `status`, `severity`, `evidence_event_ids`, `timeline`, `response_plan`, `executive_brief`). |

Constants:

- `INCIDENT_STATES = ("detected", "triaged", "investigating", "contained", "resolved", "closed")` — defined here. No other Python file under the platform root references it at this base (checked by search over all `.py` files); the status-update endpoint validates the value another way — **not verified** how.
- `SEVERITY_AR = {"low": "منخفضة", "medium": "متوسطة", "high": "عالية", "critical": "حرجة"}` — display words only. The stored `severity` column keeps the English enum.

### `classify_event_mitre` rules (in order, first match wins)

| Text contains | Severity | Tactic | Technique |
| --- | --- | --- | --- |
| `auth_fail`, `brute`, or `invalid credentials` | `high` | `TA0006 Credential Access` | `T1110 Brute Force` |
| `privilege`, `role_change`, or `admin` | `high` | `TA0004 Privilege Escalation` | `T1078 Valid Accounts` |
| `exfil` or `unauthorized_egress` | `critical` | `TA0010 Exfiltration` | `T1567 Exfiltration Over Web Service` |
| `token_reuse` | `critical` | `TA0006 Credential Access` | `T1528 Steal Application Access Token` |
| anything else | `low` | `TA0043 Reconnaissance` | `T1595 Active Scanning (Observed)` |

There is no `medium` outcome from this classifier; `medium` only appears in
`SEVERITY_AR` and in the `sev_rank` table inside `correlate_incident`.

### The built-in response plan

`correlate_incident` always writes the same three-step plan (Arabic notes
kept as written in the code):

1. `preserve_evidence`, priority 1, `requires_approval: false` — "حفظ السجلات والأدلة أولاً قبل أي تغيير".
2. `revoke_sessions`, priority 2, `requires_approval: true` — "إبطال الجلسات المشبوهة بعد موافقة المسؤول".
3. `rotate_secret`, priority 3, `requires_approval: true` — "تدوير المفاتيح المتأثرة بعد الموافقة".

`disable_account` and `isolate_device` appear only in the database check
constraint for `incident_responses.action_type`
(`migrations/versions/0007_p8_defensive_soc.py`); this file never proposes
or executes them. The `requires_approval` flags are data in the stored
plan — this file does not enforce approval before any action.

## What calls it

Only the API. A search over every `.py` file under the platform root at this
base finds exactly one production caller:

- `apps/api/app/main.py:174` —
  `from worker.soc_agent import AssetAuthorizationError, correlate_incident, ingest_security_event`.
  The import works because `main.py` (lines 28–31) adds `apps/worker` (and
  `packages/domain`, `packages/contracts`, `packages/policies`,
  `packages/providers`) to `sys.path`.

| API route (in `apps/api/app/main.py`) | Calls | Permission | Error mapping |
| --- | --- | --- | --- |
| `POST /api/v1/soc/events` (`post_soc_event`) | `ingest_security_event` | `soc:write` | `AssetAuthorizationError` → `403 POLICY_DENIED`; also increments the `soc_events_ingested_total` metric |
| `POST /api/v1/soc/incidents` (`create_soc_incident`) | `correlate_incident` | `soc:write` | `AssetAuthorizationError` → `403 POLICY_DENIED`; `ValueError` (no events) → `400 VALIDATION_ERROR`; also increments `soc_incidents_created_total` |

The other SOC routes in the same file do **not** call this module: asset
list/register/revoke, event/incident list, rule list/create, and incident
status update read or write the tables with inline SQL. The
propose-response and execute routes (`/soc/incidents/{id}/propose-response`,
`/soc/responses/{id}/execute`) do not import or call `soc_agent.py` either.

The web UI calls the API, not this module: `apps/web/src/screens/SocSecurityScreen.tsx`
calls `/soc/assets`, `/soc/events`, `/soc/rules`, `/soc/incidents`,
`/soc/incidents/{id}/propose-response`, `/soc/responses/{id}/execute`, and
`/soc/incidents/{id}/status` through `apiFetch`.

### Not called by the worker

`apps/worker/worker/main.py` does **not** import `soc_agent` — a search of
that file finds no `soc` reference at all. So even though the file lives
under `apps/worker/worker/`, none of its code runs inside the worker
process.

## What it reads and writes

| Table | Read | Written |
| --- | --- | --- |
| `authorized_assets` | Yes — one row by `(id, tenant_id)` in `assert_asset_authorized` | Yes — only the expiry update (`status = 'expired'`, with its own `conn.commit()`) |
| `security_events` | Yes — newest 50 rows for `(tenant_id, asset_id)` in `correlate_incident` | Yes — one row per call in `ingest_security_event` |
| `security_incidents` | No | Yes — one row per call in `correlate_incident` (`status='triaged'`, `evidence_event_ids`, `timeline_json`, `response_plan_json`, `executive_brief`) |
| `detection_rules` | No | No — the API rule endpoints read/write this table directly |
| `incident_responses` | No | No — no function in this file writes a response record |

It also writes one audit row per correlated incident through
`record_audit_event` (`app.helpers`), action `soc.incident_correlated`,
with metadata `{"evidence_count", "severity"}`.

Commits: `ingest_security_event` and `correlate_incident` do not call
`commit()` themselves. In the API, both run inside `db_session`
(`apps/api/app/db.py:885`), which commits on clean exit and rolls back on
exception — so the insert commits with the request. The only commit inside
this file is the asset-expiry update in `assert_asset_authorized`.

Schema source: `migrations/versions/0007_p8_defensive_soc.py` creates the
five SOC tables (`authorized_assets`, `detection_rules`, `security_events`,
`security_incidents`, `incident_responses`); `apps/api/app/db.py` also
carries SQLite DDL for `security_events` / `security_incidents` /
`incident_responses`. The tables are `FORCE ROW LEVEL SECURITY` protected
per `docs/SECURITY_SOC_ARCHITECTURE.md` — that protection lives in the
migration, **not verified** here by reading the migration's RLS lines.

## Is it active in production?

Partly — through the API, not through the worker:

- `render.yaml` at the platform root defines **no worker service**. Its
  services are the static web site (`AI-Platform`), the API
  (`a30-ai-platform-api`, Docker, `infra/containers/Dockerfile.api`,
  `python /app/apps/api/render_entrypoint.py`), Redis, and the database.
- `infra/containers/Dockerfile.worker` exists (`CMD ["python", "-m", "worker.main"]`,
  `PYTHONPATH` includes `/app/apps/worker`), but nothing in `render.yaml`
  references it, so no worker process is deployed by this file at this base.
- The API service **does** deploy this code: `apps/api/app/main.py` imports
  `worker.soc_agent` at module load, and the two `POST /api/v1/soc/*`
  routes above call it. So the ingest and correlate paths are live wherever
  the API service runs.
- Whether the live Render API is currently serving base `64bee44` (i.e.
  this exact code) is **not verified** — no live probe was run for this page.

## Tests

- `tests/unit/test_soc_incident_newest_events.py` — imports
  `correlate_incident` from `worker.soc_agent`; checks the incident is
  built from the newest events.
- `tests/unit/test_soc_pg_types.py` — imports the module as `soc_agent`;
  checks `correlate_incident` binds JSON text for datetime rows and checks
  `assert_asset_authorized` expiry behaviour (raises
  `AssetAuthorizationError` for an expired asset).

Test results were **not verified** (tests were not run for this page).

## Related files

- `docs/SECURITY_SOC_ARCHITECTURE.md` — design doc for the defensive SOC
  (P8): authorized-asset scope, MITRE classification, human-approval gate,
  RLS. Its review notes already record that this file contains no
  response-action execution function.
- `migrations/versions/0007_p8_defensive_soc.py` — the five SOC tables.
- `apps/api/app/main.py` (SOC routes, from `GET /api/v1/soc/assets`) — the
  only production caller.
- `apps/web/src/screens/SocSecurityScreen.tsx` — the UI that drives the SOC
  API routes.
