# Auto-titles for conversations — `apps/api/app/auto_title.py`

Developer page for the module that gives a conversation a short AI-generated
title. All file and function names are from the code at base commit `9f75c92`,
verified against current main `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`
("MUSE_TASKS: batch 13 (tasks 479-528)"); the module, its caller in
`apps/api/app/main.py`, and its test file are byte-identical at both commits.

Platform root in the repo:
`01_Projects/A30_AI_Executive/Implementation/AI-Platform/`

## What the module does

`maybe_autotitle` tries to name — or refresh the name of — a conversation
with one cheap model call, and returns the new title or `None`. It is a plain
helper module, not a route: it defines no FastAPI endpoint and no router.

Rules, all inside `maybe_autotitle`:

- A title is at most 3 words (`MAX_WORDS = 3`, `MAX_CHARS = 40`), in the
  conversation's own language (`TITLE_SYSTEM_PROMPT`).
- The first title is only set while the title is still a default
  (`is_default_title`: `""`, `"محادثة جديدة"`, `"New conversation"`,
  `"New Conversation"` in `DEFAULT_TITLES`), and only once the conversation
  has `FIRST_TITLE_AT = 5` messages — a greeting-only opening would give a
  useless title. If the model call failed, it is retried on later replies up
  to `RETRY_UNTIL = 16` messages; after that window it is never tried again.
- A title this module set may be refreshed every `REFRESH_EVERY = 20`
  messages, and only when the topic clearly changed: the refresh call uses
  `REFRESH_SYSTEM_PROMPT`, which tells the model to repeat the current title
  verbatim unless the topic changed.
- A manually typed or edited title is never touched. Ownership is decided by
  the last audit record (`_latest_auto_record`): the title counts as
  automatic only while its hash still equals the recorded one, so any manual
  rename makes it manual. The overwrite guard is repeated inside the
  `UPDATE` statement, so a concurrent manual rename wins.
- Any error (provider, parsing, database) is swallowed and the function
  returns `None`.

`clean_title` normalises a model reply into a usable title: first line only,
strips a `Title:` / `العنوان` prefix, quotes and markdown, trailing
punctuation, then truncates to 3 words / 40 characters; it returns `""` when
nothing usable is left.

## Routes / entry points

None in this module. The single entry point is the function
`maybe_autotitle(conn, tenant_id, conversation_id, generate)`, where
`generate` takes `[(role, content), ...]` and returns the model text (it may
raise; the caller swallows it). The function is meant to be called after the
assistant reply is stored.

## What calls it

One caller, in `apps/api/app/main.py`:

- `main.py` imports it (`from app.auto_title import maybe_autotitle`).
- `post_message` — `POST /api/v1/conversations/{conversation_id}/messages`
  (status 202) — calls it after the assistant reply is stored, and only when
  the reply did not fail (`if not reply_failed`). It passes
  `_generate_title_text` as `generate`.
- `_generate_title_text` (also in `main.py`) makes the one model call via
  `tracked_generate(_get_chat_router(), "chat_title", ...)` with
  `task_type="conversation_title"`, `complexity="low"`,
  `remaining_budget_usd=1.0`.
- When a new title is returned, `post_message` adds it to the reply payload
  as `conversation_title`. A title failure never breaks the message send:
  the reply is already stored and returned with `reply_status: "sent"`.

## What it reads and writes

Reads (all through the passed-in `conn`, tenant-scoped):

- `maybe_autotitle` — `SELECT title FROM conversations WHERE id = ? AND
  tenant_id = ?`; `SELECT COUNT(*) FROM messages WHERE tenant_id = ? AND
  conversation_id = ?`; the last `CONTEXT_MESSAGES = 10` messages
  (`sender_type, content`, first 10 for a first title, last 10 for a
  refresh, each truncated to 300 characters) to build the prompt transcript.
- `_latest_auto_record` — the newest `audit_events` row for
  `action = "conversation.autotitled"` (`AUDIT_ACTION`) for the conversation,
  to decide whether the current title is still an auto-title.

Writes:

- `maybe_autotitle` — `UPDATE conversations SET title = ?, updated_at = ?`
  with the guard in the `WHERE` clause (title still a default for a first
  title; title still equal to the current title for a refresh), timestamped
  by `_now` (which calls `app.helpers.utc_now`).
- `_record` — records ownership as an audit event via
  `app.helpers.record_audit_event` (`actor_type="system"`,
  `action="conversation.autotitled"`, `resource_type="conversation"`,
  metadata `{"title_hash": ..., "messages": total}`). Only the SHA-256 digest
  of the title is stored (`_title_hash`); the title itself is user content
  and stays out of the append-only audit log (B057). Rows written before the
  hash switch still carry the plaintext title, and `_latest_auto_record` /
  `maybe_autotitle` handle both shapes.

Imports: `hashlib`, `json`, `re`, `typing` at module level; `app.helpers`
(`record_audit_event`, `utc_now`) imported lazily inside `_record` and
`_now`. The comment on `_title_hash` notes it uses the same SHA-256 scheme
as `security.hash_token`; it does not import that module.

## Tests

`tests/unit/test_auto_title_conversations.py` — 20 test methods in 3 classes
(the suite was not run for this page, so no pass/fail is claimed):

- `TestCleanTitle` (4 tests) — `clean_title` and `is_default_title`:
  Arabic title kept and trimmed to 3 words, quotes/period/prefix removal,
  empty or garbage input returns `""`, default-title detection.
- `TestMaybeAutotitle` (11 tests) — `maybe_autotitle` against an in-memory
  SQLite stand-in (`_Conn`): default title replaced at 10 messages,
  greeting-only conversation waits for 5 messages, 4 messages stay
  untitled / 5 trigger the title, the prompt uses the first 10 messages, a
  user title is never overwritten (and no model call is spent), a manual
  rename during generation wins, a provider error keeps the default and does
  not raise, empty model output keeps the default, no retry after the
  16-message window, refresh only when the topic changes and the title is
  auto, a renamed auto-title is not refreshed. One test
  (`test_audit_metadata_stores_title_hash_not_the_title`) checks the audit
  row stores the title hash, not the title.
- `TestAutoTitleApi` (5 tests) — the end-to-end flow through the real app
  (`app.main.app` via `TestClient`, monkeypatching
  `m._generate_title_text` / `m._generate_chat_reply`): a conversation
  created without a title uses the default and is titled after 5 messages, a
  typed title is kept, a title error does not break the message and a later
  reply retries successfully, a manual rename (via
  `PATCH /api/v1/conversations/{conversation_id}`) is kept and never
  auto-titled afterwards.

## Open points

- No route exposes auto-titling directly; the only trigger is sending a chat
  message, so there is no way to re-title a conversation on demand.
- The refresh cadence is message-count based (`REFRESH_EVERY = 20`); a long
  conversation that stays on one topic keeps its first auto-title.
