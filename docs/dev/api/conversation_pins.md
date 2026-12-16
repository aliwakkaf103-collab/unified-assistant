# Conversation pins (`conversation_pins.py`)

Developer page for `apps/api/app/conversation_pins.py`
(49 lines, verified against main `8e3e5e4`; batch base `9f75c92`).
The module is the W24 pin/unpin endpoint for conversations. It exists as
its own module so `main.py` stays one import + one call (module docstring).

## What the module does

`register_conversation_pins(app, *, require_perm, ok_response, record_audit_event)`
registers one route and nothing else. Its inner handler is
`pin_conversation`. Pinning sets a flag on the conversation row; the web
list then sorts pinned conversations first, client-side, on the `pinned`
field that already rides the list response (module docstring). Deleted
conversations cannot be pinned.

## Route

- `POST /api/v1/conversations/{conversation_id}/pin` — summary "Pin or
  unpin a conversation", tag `"Conversations"`, registered by
  `register_conversation_pins`.
- Route-level guard: `Depends(require_chat_user_scope("chat"))`
  (`require_chat_user_scope` from `app.deps`).
- Per-request permission: `ctx: TenantContext = Depends(require_perm("conversation:write"))`
  (`require_perm` from `app.deps`, passed in by `main.py`).
- Request body: `ConversationPinRequest` (`packages/contracts/contracts/__init__.py`,
  line 597) — a single field, `pinned: bool`. `true` pins, `false` unpins.
- `pin_conversation` first validates the id with `require_uuid(conversation_id, "conversation_id")`
  (`require_uuid` from `app.helpers`).
- Response: `ok_response(request, {"id": conversation_id, "pinned": body.pinned})`
  (`ok_response` from `app.envelope`). The `pinned` value echoed is the
  requested value, not a re-read of the stored row.

## What it reads and writes

All database work runs inside `db_session(tenant_id=ctx.tenant_id)`
(`db_session` from `app.db`).

- Reads: `SELECT id FROM conversations WHERE id = ? AND tenant_id = ? AND deleted_at IS NULL`.
  If no row matches, `pin_conversation` raises `ApiError(404, "NOT_FOUND", "Conversation not found")`
  (`ApiError` from `app.deps`). The `deleted_at IS NULL` check is what
  blocks pinning a deleted conversation, and the `tenant_id` check scopes
  the row to the caller's tenant.
- Writes: `UPDATE conversations SET pinned = ? WHERE id = ? AND tenant_id = ?`.
  The value is a real boolean on PostgreSQL and `1`/`0` on other dialects
  (`bool(body.pinned) if conn.dialect == "postgresql" else (1 if body.pinned else 0)`).
  No other column is touched.
- Audit: `record_audit_event` (`record_audit_event` from `app.helpers`,
  passed in by `main.py`) records one event per call with
  `actor_type="user"`, `actor_id=ctx.user_id`,
  `action="conversation.pinned"` when pinning and
  `"conversation.unpinned"` when unpinning, `resource_type="conversation"`,
  `resource_id=conversation_id`, `outcome="success"`, plus
  `correlation_id=ctx.correlation_id` and `trace_id=ctx.trace_id`.

Note: the module imports `utc_now` from `app.db` but never calls it.

## What calls it

- `main.py` line 193 imports `register_conversation_pins` from
  `app.conversation_pins`, and line 5206 calls it with
  `require_perm=require_perm`, `ok_response=ok_response`,
  `record_audit_event=record_audit_event`.
- HTTP caller: the web client. `togglePin(id, pinned)` in
  `apps/web/src/screens/ConversationsScreen.tsx` (line 1249) POSTs
  `` `/conversations/${id}/pin` `` with body `{ pinned }` via `apiFetch`
  (base `/api/v1`, `apps/web/src/api/client.ts`), then reloads the list.
  It is wired to the pin/unpin item in the conversation row menu
  (`ConversationsScreen.tsx`, line 1694).
- Consumers of the flag: `isPinned` (`ConversationsScreen.tsx`, line 311)
  reads the `pinned` field (accepts `true`, `1`, `"1"`), and
  `sortPinnedFirst` (`apps/web/src/screens/conversationsMemo.ts`, line 9)
  sorts pinned rows first (`ConversationsScreen.tsx`, line 985). The list
  endpoint that supplies the field is the `SELECT * FROM conversations
  WHERE tenant_id = ? AND deleted_at IS NULL` query in `main.py`
  (line 2779).

## Tests

No test covers this module. No test file names `conversation_pins.py`,
`register_conversation_pins`, or `pin_conversation`, and there is no
`apps/api/tests` directory at all, so the route has no API-level test.

The nearest coverage is web-side and client-only — it exercises the
`pinned` flag's meaning, not the endpoint or this module:

- `apps/web/tests/unit/conv-pin-w24.test.ts` tests `isPinned` (PostgreSQL
  booleans and SQLite `0`/`1`/`"1"` read the same way) and that the
  `pinConv` / `unpinConv` / `pinnedConv` strings exist in Arabic and English.
- `apps/web/src/screens/pinIconSvg.test.tsx` tests that the pin marker is
  an inline SVG (`IconPin`), not an emoji.

Not to be confused with: `scripts/pinning_review.py`, which is about
Python dependency pinning, not conversation pins; and
`apps/api/app/memory_pins.py` (`check_can_pin`, `is_pinned`,
`parse_expiry`), which pins memory items, a separate feature.
