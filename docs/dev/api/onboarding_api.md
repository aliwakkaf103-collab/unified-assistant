# Onboarding API — `apps/api/app/onboarding_api.py`

Developer page for the onboarding-checklist module. All paths are relative
to the platform root
(`01_Projects/A30_AI_Executive/Implementation/AI-Platform/`), and every
claim below is checked against the source as of current main
`8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25` (base commit for this batch is
`9f75c92`; the module is identical at both commits).

## What the module does

`onboarding_api.py` (32 lines, P28) answers one question: how far has the
signed-in caller got through their first-use checklist — first chat, first
memory, first document, first task. Its module docstring states the design:
the four steps are "derived from the caller's own rows (nothing is stored),
so it cannot drift", and "dismissal is a client-side choice".

`get_onboarding` runs one existence query per step and returns
`{"steps": [{"key": ..., "done": ...}, ...], "done": <n>, "total": 4,
"complete": <done == 4>}`. A step is done when its query returns a row
(`fetchone() is not None`); `done` counts the done steps and `complete` is
true only when all four are done.

## Routes / entry points

One route, registered by `register_onboarding`:

- `GET /api/v1/onboarding` — summary "Onboarding checklist status for the
  caller", tag `Account`, handler `get_onboarding`
  (`register_onboarding` calls
  `app.get("/api/v1/onboarding", ...)(get_onboarding)`).

Auth: `get_onboarding` takes `ctx: TenantContext =
Depends(get_current_context)` (`app/deps.py`, `get_current_context`),
so the caller must present a bearer token or the `ai_access_token` cookie;
without one `get_current_context` raises 401 `UNAUTHENTICATED`. There is
no tier check and no permission check on this route (unlike routes that
use `require_tier` / `require_perm` in `main.py`). The response goes
through `ok_response` (`app/envelope.py`), so the payload is wrapped as
`{"data": {...}, "meta": {"request_id": ..., "schema_version": ...}}`.

## ⚠ Not wired into the app — the route is defined but unreachable

`register_onboarding` is never called. `main.py` — the app entry point
(`render_entrypoint.py` runs `uvicorn app.main:app`) and the sole place
where every sibling `register_*` function is invoked — contains zero
occurrences of `onboarding`, checked at base commit `9f75c92` and at
current main `8e3e5e4`. Nothing else in the repo calls it either (no other
file in the full repo tree references the module; see "Open" below for the
one search that could not be run git-free).

Consequences, all following from the code:

- `GET /api/v1/onboarding` is not served by the live API, even though the
  route is listed in `openapi.yaml` (`/api/v1/onboarding:`, line 9117,
  tag `Account`, same summary). The contract and the app disagree; the
  app is the record.
- The web caller fails silently by design: `Onboarding.tsx` fetches the
  endpoint and, on failure, hides the card (`apiFetch<Status>
  ("/onboarding").then(..., () => undefined); // a failed check just hides
  the card`), so a missing route surfaces as "no onboarding card" rather
  than an error.
- Fix is one line in `main.py` (import `register_onboarding` from
  `app.onboarding_api` and call `register_onboarding(app)` alongside the
  other `register_*` calls); that change is outside this docs-only page.

The module docstring says the code is "kept out of main.py on purpose" —
that describes keeping the handler in its own module, not omitting the
registration call. Do not read it as the registration being intentionally
absent.

## What calls it

The only caller is the web frontend:

- `apps/web/src/wave8/Onboarding.tsx` — `Onboarding` calls
  `apiFetch<Status>("/onboarding")`; `apiFetch` (`apps/web/src/api/
  client.ts`, line 5) prefixes `API_BASE`, default `"/api/v1"`, so the
  request is `GET /api/v1/onboarding`. Its `Status` type
  (`{steps: OnboardingStep[]; done: number; total: number; complete:
  boolean}`) matches the shape `get_onboarding` returns.
- `apps/web/src/wave8/Wave8.tsx` (line 25) renders `<Onboarding
  userId={userId} onGo={onSelect} />` on the `dashboard` screen only.
- Dismissal is entirely client-side, as the module docstring says:
  `isDismissed` / `dismissKey` in `Onboarding.tsx` store
  `a30_onboarding_dismissed:<userId> = "1"` in `localStorage`; no
  dismissal state ever reaches the API.

No API module, worker, or script calls `get_onboarding` or
`register_onboarding`.

## What it reads and writes

Reads only — the module contains no `INSERT`, `UPDATE`, or `DELETE`.
`get_onboarding` opens one session with `db_session(tenant_id=
ctx.tenant_id)` (`app/db.py`, `db_session`) and runs the four queries in
`_QUERIES`, each `SELECT 1 ... LIMIT 1` scoped to the caller's tenant and
user id:

| Step key | Table(s) read | Condition (`get_onboarding` via `_QUERIES`) |
| --- | --- | --- |
| `chat` | `conversations`, `messages` | conversation by this tenant + `created_by` = caller, with at least one message in it from `sender_type = 'user'` |
| `memory` | `memory_items` | `tenant_id` + `owner_user_id` = caller, `status IN ('candidate', 'active')` |
| `document` | `documents` | `tenant_id` + `owner_id` = caller, `status != 'deleted'` |
| `task` | `tasks` | `tenant_id` + `created_by` = caller |

Writes: none. No rows are created or changed; the checklist is computed
fresh on every call.

## Tests covering it

None. No test file names the module:

- The full recursive tree listing of the repo at current main (1,721
  paths, not truncated) contains no test path mentioning `onboarding`;
  the only two `onboarding` paths in the whole repo are
  `onboarding_api.py` and `Onboarding.tsx`.
- `tests/test_platform.py`, `tools/android-smoke/smoke.mjs`,
  `scripts/postdeploy_smoke.py`, and `scripts/smoke_with_auth.py` each
  contain zero mentions of `onboarding` (checked by direct fetch).
- The web side has no test for it either: `Onboarding.tsx` documents
  `OnboardingView` as a "pure view ... so it can be tested without a
  network", but no `*nboarding*.test.*` file exists in
  `apps/web/src/`.

So `get_onboarding`, `register_onboarding`, and the four `_QUERIES`
predicates are untested, and — because the route is unwired (above) —
the endpoint has no live-probe coverage either.

## Open

- Repo-wide content search for `register_onboarding` / `onboarding`
  callers could not be run git-free: the GitHub code-search API requires
  authentication (401 unauthenticated). The "not wired" claim rests on
  `main.py` (the sole registration site and app entry point) containing
  no `onboarding` reference at either commit, plus the full tree listing
  showing no other onboarding-related file. If the lead can run a
  repo-wide content search, it should confirm no other registration site
  exists.
- Whether the missing `register_onboarding(app)` call in `main.py` is an
  oversight or a deliberate hold (e.g. P28 not yet shipped) is not
  recorded anywhere in the code; the lead / owner decides, and the
  one-line fix above is the change if it is an oversight.
