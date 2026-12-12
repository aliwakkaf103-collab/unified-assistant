# HealthPanel

Developer page for `apps/web/src/admin/HealthPanel.tsx` (87 lines at base `0ac4617a`). The owner-only platform health card shown at the top of the admin screen.

## Exports

| Export | Line | Behaviour |
| --- | --- | --- |
| `Health` (type) | 8 | shape of `GET /admin/health`: `git_commit`, `accounts`, `tenants_active`, `tasks` (`by_status`, `completed_24h`, `failed_24h`, `last_completed_at`), `messages_24h`, `outbox_pending`, `audit_events_24h`, `worker_heartbeat_age_seconds`, `llm_key_present`, `generated_at` |
| `HEARTBEAT_STALE_SECONDS = 120` | 22 | a heartbeat older than this counts as stale |
| `workerState(age)` | 24 | `"unknown"` for null or undefined, `"stale"` above 120 s, else `"ok"` |
| `WorkerAlarm({ ageSeconds })` | 30 | red error banner (`healthWorkerAlarm`) only when the state is stale; renders nothing otherwise |
| `HealthPanel()` | 37 | the card |

## Behaviour of `HealthPanel`

- Loads once on mount with `apiFetch<Health>("/admin/health")` (line 47). A refresh button repeats the call. During a reload the card keeps its data (`setState` keeps `"ready"`, line 44).
- Four states (line 40): `loading` shows a card with `loadingData`; `error` shows a banner with a retry button; `forbidden` renders nothing; `ready` shows the card.
- A 403 from the API hides the panel without an error (`ApiClientError` with `status === 403`, lines 50-53). The server enforces the gate: `admin_health` requires `require_tier("super_admin")` and then checks the user's email against `allowed_emails()`, answering 403 `POLICY_DENIED` otherwise (`apps/api/app/main.py` lines 1690-1700). The panel is not a security boundary.
- The card shows: worker badge with age in seconds (hidden when unknown), LLM key present yes or no, git commit (`dir="ltr"`), tasks completed and failed in 24 h, last completed time, messages in 24 h, outbox pending, account count, task counts by status (labels through `statusLabel`), and the generated-at time. Times use `formatDateTime(value, lang)` from `i18n/formatTime.ts`.
- Missing numbers print as 0, a missing commit as "-".
- `audit_events_24h` and `tenants_active` are in the type but not rendered.

## Arabic wording (pinned)

`healthWorker` is "منفّذ المهام" and `healthWorkerAlarm` must contain "منفّذ المهام" (`apps/web/src/i18n/arCopy.test.ts` lines 91-92). Other labels: `healthTitle` "صحة المنصة", `healthWorkerOk` "شغّال", `healthWorkerStale` "متوقف", `healthWorkerUnknown` "غير معروف" (`translations.ts` lines 121 and 135-137).

## Who uses it

`apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx` imports `HealthPanel` (line 14) and renders it first in `mode === "admin"` (line 734).

## Tests

No test file covers this panel, and `WorkerAlarm` and `workerState` have no direct test. The only pinned part is the Arabic wording above. Not to be confused with `IntegrationHealthPanel` in `apps/web/src/admin/security/`, which has its own tests.
