# API: share conversation summary — `apps/api/app/share_summary.py`

Emails a plain-text excerpt of one conversation to the caller's own email
address. All file and function names are from the code fetched from current
`main` (HEAD `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`, verified 2026-12-05);
task base commit `9f75c92`. Nothing here describes a model call, a background
worker, or a queue: the summary is built synchronously inside the request and
the mail send is non-strict, so a lost mail never fails the request
(`register_share_summary`).

Platform root in the repo:
`01_Projects/A30_AI_Executive/Implementation/AI-Platform/`

## What the module does

File: `apps/api/app/share_summary.py`

- `build_summary(title, messages)` — pure function. Takes the newest
  messages, oldest first, and renders a plain-text transcript excerpt: a
  `Conversation: <title>` header, then one `[<created_at>] You:` /
  `[<created_at>] A30:` label per message (`sender_type == "user"` maps to
  `You`, anything else to `A30`), content split per line. No model call, no
  cost. Caps at the newest `MAX_MESSAGES` (20) messages and truncates the
  body at `MAX_BODY_CHARS` (4000) characters, appending `[... truncated]`.
- `_iso(text)` — wraps a non-blank run in U+2068/U+2069 (first-strong
  isolate / pop directional isolate) so a mixed Arabic/English line is not
  reordered by the mail client's bidi pass. `build_summary` isolates the
  title and every content line.
- `register_share_summary(app, *, require_perm, ok_response)` — registers
  the single route (below) on the FastAPI app and holds the whole request
  flow: validate, read, build, send, audit, respond.

## Routes / entry points

One route, registered by `register_share_summary`:

- `POST /api/v1/conversations/{conversation_id}/share-summary`
  (`share_summary`, tag `Conversations`, summary "Email a summary of this
  conversation to myself"). Guards: `Depends(require_chat_user_scope("chat"))`
  and `ctx: TenantContext = Depends(require_perm("conversation:read"))`.
  `conversation_id` is validated with `require_uuid` from `app.helpers`.
  Response is `ok_response(request, {"id": conversation_id, "channel": channel})`
  where `channel` is the mail channel actually used (`"log"`, `"gmail"`, or
  `"smtp"`).

## What calls it

- `apps/api/app/main.py:195` imports it
  (`from app.share_summary import register_share_summary`) and
  `apps/api/app/main.py:5208` calls
  `register_share_summary(app, require_perm=require_perm, ok_response=ok_response)`
  during app setup. No other caller was found on current `main`; the module
  is only reached through this one registration.

## What it reads and writes

Reads (all inside `share_summary`, one `db_session(tenant_id=ctx.tenant_id)`
block):

- `conversations` — `SELECT id, title ... WHERE id = ? AND tenant_id = ? AND deleted_at IS NULL`. Missing row raises `ApiError(404, "NOT_FOUND", "Conversation not found")`.
- `users` — `SELECT email, display_name ... WHERE id = ?` for the calling
  user (`ctx.user_id`). No row or no email raises
  `ApiError(400, "VALIDATION_ERROR", "No email address on this account")`.
  The summary is sent only to this address — the caller's own email.
- `messages` — `SELECT sender_type, content, created_at ... WHERE tenant_id = ? AND conversation_id = ? ORDER BY sequence_no DESC LIMIT ?`
  (limit `MAX_MESSAGES`), then reversed so `build_summary` receives them
  oldest first.

Writes:

- Mail, via `app.services.transactional_mail._send_with_channels` (imported
  inside `share_summary`) with `kind="conversation_summary"`,
  `strict=False`, and `log_context="conversation summary body logged"`.
  The message is built by `build_plain_message(sender, recipient, f"A30 summary: {title}", body)`.
  The module docstring states the channel cascade is Gmail API → SMTP → log
  and that kind `"conversation_summary"` carries the per-kind rate guard
  (5/hour default). Because `strict=False`, a failed send does not raise.
- Audit — `record_audit_event` (from `app.helpers`) with
  `action="conversation.summary_shared"`, `resource_type="conversation"`,
  `resource_id=conversation_id`, `outcome="success"`, plus the caller's
  `correlation_id` / `trace_id` from `ctx`.

The module writes nothing else: no conversation, message, or user row is
created or changed.

## Tests

File: `tests/unit/test_share_summary_p02.py` (115 lines). It is the only
test file that names this module (checked against the full file tree on
current `main`).

- `TestBuildSummary` — unit tests on `build_summary`:
  `test_oldest_first_and_roles`, `test_arabic_lines_are_isolated`,
  `test_truncation` (body stays within `MAX_BODY_CHARS`, contains
  `"truncated"`).
- `TestShareEndpoint` — end-to-end tests against the real app
  (`TestClient(app)`, temp SQLite DB via `init_db`): creates a user and a
  conversation, inserts one message, then
  `test_share_to_self_via_log_channel_in_dev` (expects 200, channel in
  `("log", "gmail", "smtp")`, and at least one `audit_events` row with
  `action = 'conversation.summary_shared'`),
  `test_unknown_conversation_404` (expects 404),
  `test_anonymous_401` (expects 401 or 403).

Note: the tests were read, not run, for this page — no pass/fail claim is
made here.

## Open points

- The per-kind rate guard (5/hour default) and the Gmail → SMTP → log
  cascade are stated in this module's docstring; the guard itself lives in
  `app.services.transactional_mail._send_with_channels`, not in this file.
- The mail log entry for a sent summary (if any) is written inside
  `_send_with_channels`, not by this module.
