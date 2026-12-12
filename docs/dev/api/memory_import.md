# Memory import (`memory_import.py`)

Imports memory items from a Markdown document into `memory_items`, bounded
and noise-filtered. Bullets under headings become candidate memory items
(`status` `'candidate'`), so nothing reaches the chat context before the
normal approval step. Noise — empty lines, code fences, images, bare links,
tiny fragments — is dropped, and the call is capped in both input size and
item count. Source: `apps/api/app/memory_import.py` (P11, 122 lines).

Verified against current `main` HEAD `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`
(`MUSE_TASKS: batch 13 (tasks 479-528)`); the module is byte-identical at the
batch-12 base commit `9f75c92`.

## What the module does

- `parse_markdown_items(markdown, stats=None)` — pure parser. It walks the
  Markdown line by line, truncates the input to `MAX_MARKDOWN_CHARS`
  (10,000), and returns a list of `{subject, content}` dicts. The most
  recent `#`–`######` heading becomes the `subject` of the bullets under it
  (heading truncated to 120 characters); a bullet with no heading above it
  takes its subject from the first words of its own content. Source:
  `parse_markdown_items` in `apps/api/app/memory_import.py`.
- `parse_markdown_items` accepts `-`, `*`, `+`, and numbered (`1.`, `1)`)
  bullets, and drops: lines inside `` ``` `` code fences, empty lines,
  image bullets (`![...`), bare-link bullets (`http://` / `https://`),
  content shorter than `MIN_CONTENT_CHARS` (8), and all-caps lines shorter
  than 30 characters ("shouty boilerplate"). Markdown links are reduced to
  their link text and `*`, `` ` ``, `_`, `#` characters are stripped before
  the length check. Source: `parse_markdown_items`.
- `parse_markdown_items` checks the raw bullet text with
  `policies.contains_secret` before any tag-stripping (stripping would
  mangle token shapes) and drops secret-looking bullets, counting them in
  `stats["secrets"]` when a `stats` dict is passed. Source:
  `parse_markdown_items`.
- `parse_markdown_items` caps the result at `MAX_ITEMS` (50) items and
  truncates each `subject` to 200 characters and each `content` to
  `MAX_CONTENT_CHARS` (500). Source: `parse_markdown_items`.
- `MemoryImportRequest` — request body model: a single `markdown` string,
  `min_length=1`, `max_length=MAX_MARKDOWN_CHARS` (10,000). Source:
  `MemoryImportRequest` in `apps/api/app/memory_import.py`.

## Routes / entry points

- `POST /api/v1/memory/import`, status `201`, tag `Memory`, summary
  "Import memory items from Markdown (bounded, noise-filtered)". The only
  route this module registers, via `register_memory_import(app, *,
  require_perm, ok_response)`. Source: `register_memory_import` /
  `import_memory_markdown` in `apps/api/app/memory_import.py`.
- `import_memory_markdown(request, body, ctx)` — the handler. It requires
  the `memory_own` chat-user scope (`Depends(require_chat_user_scope("memory_own"))`)
  and the `memory:write` permission (`ctx: TenantContext =
  Depends(require_perm("memory:write"))`). It calls `parse_markdown_items`,
  then re-filters the parsed items with `contains_secret` on both `content`
  and `subject`, counts `skipped_secrets` as the parse-time secret drops
  plus anything dropped by this second filter, inserts the survivors, and
  returns `{"imported": <n>, "ids": [...], "skipped_secrets": <n>}` with
  status `201`. Source: `import_memory_markdown`.
- No other entry point: `parse_markdown_items` is called only from
  `import_memory_markdown`, and nothing else in the API imports it. Source:
  `apps/api/app/memory_import.py`; `apps/api/app/main.py` imports only
  `register_memory_import` from this module.

## What calls it

- `apps/api/app/main.py:5209` calls
  `register_memory_import(app, require_perm=require_perm,
  ok_response=ok_response)` at startup (imported at `main.py:196`). That is
  the only caller: the route is registered once when the FastAPI app is
  built, and from then on it is reached by HTTP clients calling
  `POST /api/v1/memory/import`. No worker, job, or other module calls into
  this module.

## What it reads and writes

Reads:

- The request body (`MemoryImportRequest.markdown`). Source:
  `import_memory_markdown`.
- `policies.contains_secret` for the secret check on raw bullets and on the
  parsed subject/content. Source: `parse_markdown_items`,
  `import_memory_markdown`.
- The database through `app.db.db_session(tenant_id=ctx.tenant_id)` and the
  current time through `app.db.utc_now`; the tenant context comes from
  `app.deps.TenantContext` via `require_perm`. Source:
  `import_memory_markdown`.

Writes:

- One `INSERT INTO memory_items` row per surviving item, with
  `id` a fresh `uuid.uuid4().hex`, `tenant_id` from the caller context,
  `project_id` `NULL`, `memory_type` `'semantic'`, `status` `'candidate'`,
  `sensitivity` `'internal'`, `confidence` `0.6`, `source`
  `'markdown_import'`, `provenance` `'{}'`, `owner_user_id` from the caller
  context, `category` `'fact'`, and `created_at` / `updated_at` from
  `utc_now()`. Source: `import_memory_markdown`.
- An audit event via `app.helpers.record_audit_event` — action
  `"memory.imported"`, `resource_type` `"memory"`, `outcome` `"success"`,
  actor type `"user"` with the caller id, plus the request's
  `correlation_id` and `trace_id` — but only when at least one item was
  imported (`if ids:`). Source: `import_memory_markdown`.
- It never updates or deletes rows, never touches `project_id`, and never
  writes an item with any status other than `'candidate'`.

## Tests

- `tests/unit/test_memory_import_p11.py` (126 lines) is the covering test
  file; no other test file names this module (checked the full
  `tests/unit/` listing of 578 files, plus `tests/security/` and
  `tests/integration/` listings). Its `TestMarkdownParsing` covers
  `parse_markdown_items` directly: bullets under headings get the heading
  as subject (`test_bullets_under_headings`), code-fence / image / bare-link
  / too-short / non-bullet lines are dropped while link text is kept
  (`test_noise_is_dropped`), and the result is capped at `MAX_ITEMS`
  (`test_item_cap`). Its `TestImportEndpoint` exercises the live route
  through `app.main.app` with a SQLite test database:
  `test_import_creates_candidates_not_active` posts two bullets and checks
  `201`, `imported == 2`, and that both stored rows have `status`
  `'candidate'` and `source` `'markdown_import'`;
  `test_empty_parse_still_201_with_zero` posts text with no bullets and
  expects `201` with `imported == 0`;
  `test_secret_looking_bullets_are_dropped` posts a `ghp_` token bullet and
  expects it dropped, `skipped_secrets == 1`, and no stored row containing
  the token; `test_oversize_body_rejected` posts 10,001 characters and
  expects `422`. Source: `tests/unit/test_memory_import_p11.py`.
- The test file was read and its claims checked against the module; the
  test suite was not executed for this page.
