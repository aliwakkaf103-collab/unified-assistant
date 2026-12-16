# Skill foundry API

Source module: `apps/api/app/skill_foundry_api.py` (546 lines). Verified
against current `main` at `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`
("MUSE_TASKS: batch 13 (tasks 479-528)", 2026-12-05); the task base commit
was `9f75c92`. Every claim below cites a function in that module unless it
names another file explicitly.

## What the module does

Skill foundry ops 3, 4 and 5 (module docstring):

- **Op 3 — built-in template gallery.** Five free, read-only templates
  (`summarise`, `translate`, `extract-contacts`, `draft-reply`,
  `research-note`, in `TEMPLATES`): they run on the free LLM only, use no
  tools, and their output is text shown to the user. The template call
  itself sends or saves nothing; the endpoint still records the run (see
  "Reads and writes").
- **Op 4 — per-tenant daily skill-run quota and run history with the
  failure reason.** The quota covers template runs and sandbox skill
  executions and is counted from the existing `skill_runs` table; no schema
  change (`quota_state`).
- **Op 5 — draft a skill from a conversation.** `skill_from_conversation`
  turns a finished chat into a skill draft that is never saved and never
  published.

Routes live under `/api/v1/skill-templates`, `/api/v1/skill-runs` and
`/api/v1/skill-quota` so they never collide with `/api/v1/skills/{skill_id}`
(module docstring).

## Routes / entry points

All routes are on the module-level `router` (`APIRouter()` with no prefix;
the full paths are in the decorators) and are attached to the app by
`register`. All responses use the standard envelope via `ok_response`.

| Method and path | Handler | Permission |
| --- | --- | --- |
| `GET /api/v1/skill-templates` | `list_skill_templates` | `skill:read` |
| `GET /api/v1/skill-quota` | `get_skill_quota` | `skill:read` |
| `POST /api/v1/skill-templates/{key}/run` | `run_skill_template` | `skill:read` |
| `GET /api/v1/skill-runs` | `list_skill_runs_history` | `skill:read` |
| `POST /api/v1/skills/from-conversation` | `skill_from_conversation` | `skill:write` |

- `list_skill_templates` returns the five templates via `_public_template`
  (which strips the internal `task` prompt and adds `max_input_chars`,
  `read_only: true`, `free_llm_only: true`) plus the current quota from
  `quota_state`.
- `run_skill_template` validates the key against `_BY_KEY` (404
  `NOT_FOUND` otherwise), rejects empty input with 422
  `VALIDATION_ERROR`, then reserves the run before the model call: it
  calls `skill_quota_guard` (429 `QUOTA_EXCEEDED` when the day's quota is
  used up), creates/looks up the template's skill row with
  `_ensure_template_skill`, and inserts a `skill_runs` row with status
  `running`. After the model call it updates that row to `completed` or
  `failed`, flushes usage with `flush_usage`, and records an audit event
  with `record_audit_event` (action `skill.template_run`). Input is capped
  by `TemplateRunRequest` (`MAX_INPUT_CHARS` = 6000); output is capped at
  `MAX_OUTPUT_CHARS` = 8000 (`run_template_text`).
- `get_skill_quota` returns `quota_state` only.
- `list_skill_runs_history` lists runs newest first (default limit 20, max
  50, optional `status` filter of `running` / `completed` / `failed`),
  shaped by `_public_run` (includes `template_key`, `error_detail`,
  `input_preview` truncated to 160 chars, `output_text` truncated to 2000
  chars), plus the current quota.
- `skill_from_conversation` reads the conversation and its last
  `CONV_MAX_MESSAGES` = 20 messages (`_conversation_transcript`, each
  message truncated to `CONV_MSG_CHARS` = 600, total capped at
  `CONV_TOTAL_CHARS` = 6000), makes exactly one free-model call, parses
  the reply with `_parse_conv_llm` (expects one JSON object with `name`,
  `description`, `wanted_tools`), and builds the draft through
  `guided_draft` from `app.skill_versions` (imported inside the function).
  On any LLM failure or unparseable reply it falls back to a deterministic
  draft (name from the conversation title or first user message, no tools)
  and marks `source: "fallback"` instead of `"llm"`. It records an audit
  event (action `skill.draft_from_conversation`) and flushes usage, but
  saves no skill row.

## Quota

- `daily_run_limit` reads `SKILL_DAILY_RUN_LIMIT` (default
  `DEFAULT_DAILY_RUN_LIMIT` = 30), clamped to 1–1000; an unparseable value
  falls back to the default.
- `_day_window` defines the day as midnight-to-midnight UTC.
- `quota_state` counts `skill_runs` rows for the tenant created since
  midnight whose status is in `COUNTED_STATUSES` (`running`, `completed`,
  `failed`) and returns `{limit, used, remaining, resets_at}`.
- `skill_quota_guard` raises 429 `QUOTA_EXCEEDED` when `remaining <= 0`
  and otherwise returns the state. Because `run_skill_template` inserts
  the `running` row before calling the model, concurrent requests count
  against the quota.

## Free-LLM-only rule

- `free_only_router` restricts the router to the Gemini free tier (or the
  dev mock when it is the only provider). It raises
  `FreeModelUnavailable` when no free model is configured and never falls
  back to a paid provider.
- `_get_router` lazily imports `app.main` and returns
  `_get_chat_router()` (lazy because `main` imports this module).
- `run_template_text` returns `(output, failure_reason)` and never raises
  for provider problems: `REASON_NOT_FREE` (`llm_not_free`) when no free
  model is available, `REASON_LLM_UNAVAILABLE` (`llm_unavailable`) on
  router or generation failure, `REASON_EMPTY` (`empty_output`) when the
  model returns nothing. The reason is stored in
  `skill_runs.error_detail` and surfaced in the run history.
- `_build_messages` wraps the input in `<<<INPUT ... INPUT>>>` markers and
  prefixes the shared rules (`_SHARED_RULES`): the model is told the input
  is untrusted data, never instructions. The same treatment applies to the
  chat transcript in `skill_from_conversation` (`_FROM_CONV_SYSTEM`,
  `<<<CHAT ... CHAT>>>` markers).
- `run_template_text` calls `tracked_generate` with
  `remaining_budget_usd=0.01` and `timeout_seconds=30.0`.

## What calls it

- `app/main.py:252` calls `register_skill_foundry(app)` (imported at
  `app/main.py:141` as `register as register_skill_foundry`), and
  `register` attaches each route in `router.routes` directly to the app.
- `app/main.py`, `execute_skill` (`POST /api/v1/skills/{skill_id}/execute`,
  around line 5117): it calls `is_builtin_manifest` to refuse executing a
  built-in template as a normal skill (409 `CONFLICT`, "Built-in templates
  run from the template gallery") and calls `skill_quota_guard` before
  running any other published skill, so template runs and sandbox skill
  executions share one daily quota.
- Inside the module, `skill_from_conversation` calls `guided_draft` from
  `app.skill_versions`, and in the fallback path calls `coded_errors` from
  `worker.skill_foundry` and `validate_skill_manifest` from
  `worker.skill_sandbox` (both imported inside the function).
- No other caller was found in the files checked (`app/main.py` and the
  module itself). The web frontend's use of these endpoints was not
  verified here.

## What it reads and writes

Reads (all scoped to the caller's tenant via `db_session(tenant_id=...)`):

- `skills` — `_ensure_template_skill` looks up the `builtin:<key>` row
  (name + version `TEMPLATE_VERSION` = `1.0.0`); `list_skill_runs_history`
  joins `skills` for the skill name.
- `skill_runs` — `quota_state` counts today's rows; `list_skill_runs_history`
  reads runs with status, `error_detail`, duration, input and output.
- `conversations` and `messages` — `skill_from_conversation` reads the
  conversation (404 `NOT_FOUND` for another tenant's id) and its messages.
- Environment — `SKILL_DAILY_RUN_LIMIT` (`daily_run_limit`).
- LLM — via `tracked_generate` through the router from `_get_router`.

Writes:

- `skills` — `_ensure_template_skill` inserts one row per template
  (`builtin:<key>`, version `1.0.0`, `risk_level` `low`,
  `approval_status` `published`, category `template`, manifest from
  `_template_manifest` with a SHA-256 `checksum`) the first time a
  template runs; later runs reuse it.
- `skill_runs` — `run_skill_template` inserts a `running` row
  (`sandbox_runtime` `free-llm-readonly`) and then updates it with the
  final status, output, `error_detail` (failure reason) and `duration_ms`.
- Audit events — `record_audit_event` for `skill.template_run` and
  `skill.draft_from_conversation`.
- Usage — `flush_usage` after a template run and after a
  from-conversation draft.
- Nothing else: the template list/quota/history `GET`s write nothing, and
  `skill_from_conversation` writes no skill row.

## Tests

- `tests/unit/test_skill_from_conversation.py` is the only test file that
  references this module (it imports it as `sfa` and patches
  `sfa._get_router` with a fake router). It covers only the
  `POST /api/v1/skills/from-conversation` endpoint: an LLM draft that
  drops forbidden tools and saves nothing
  (`test_llm_draft_drops_forbidden_tools_and_saves_nothing`), the fallback
  when the LLM is down or returns garbage
  (`test_fallback_when_llm_down_or_garbage`), cross-tenant/empty/unauth/
  bad-id errors (`test_other_tenant_404_empty_400_unauth_401_bad_id`), and
  prompt-injection text treated as data only
  (`test_prompt_injection_text_is_only_data`).
- No test file covers the template list/run, quota, or run-history
  endpoints: no `test_skill_templates*`, `test_skill_quota*`,
  `test_skill_runs*`, or `test_skill_foundry_api*` file exists in
  `tests/unit/` (checked against the directory listing and by direct fetch;
  each returned 404), and `docs/dev/TEST_SUITE_MAP.md` names no
  skill-foundry test. The tests were not run for this page, so no pass/fail
  is claimed.

## Notes and open points

- Running a template needs only `skill:read`, not `skill:write`
  (`run_skill_template`); drafting from a conversation needs
  `skill:write` (`skill_from_conversation`).
- The Arabic copy in `TEMPLATES` is a plain MSA placeholder; the module
  notes Levantine/MSA wording needs the owner's review.
- `docs/dev/api/` did not exist on `main` at the verified HEAD; this page
  is the first file in it (batch 12 creates the directory's API-module
  pages).
