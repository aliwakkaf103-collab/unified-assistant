# Flow: chat message — from send to stored reply

What happens today, step by step, when the owner sends a chat message and A30's
reply lands in the thread. All file and function names are from the code at
base commit `64bee44`. Nothing here describes a queue, a background worker, or
streaming: the chat reply is generated **synchronously inside the API
request** (see "What the worker does not do" below).

Platform root in the repo:
`01_Projects/A30_AI_Executive/Implementation/AI-Platform/`

## 1. Web: compose and send

File: `apps/web/src/screens/ConversationsScreen.tsx`

- `handleSend(e)` — the composer submit handler. Trims the text, takes the
  attachments whose upload finished (`pendingAtts` with status `"ready"`),
  refuses to send while an upload is still in flight or a send is already
  running. An attachment-only message falls back to the first filename as its
  caption (the API requires `content` of at least 1 character). A composer
  filled by voice transcription counts as a voice send (`voiceDraftRef`), so
  the reply later autoplays its TTS audio.
- `postMessage(body, attachments, sentViaVoice)` — the actual send, shared by
  `handleSend` and the failed-bubble retry (`retryFailedSend`).
  - Create-on-first-message: if no conversation is selected yet, it first
    calls `POST /conversations` (`{ project_id }`) so no empty dead
    conversations pile up; the title is left for the AI to name.
  - Then `POST /conversations/{id}/messages` with
    `{ content: body, attachments }`, via `apiFetch` from
    `apps/web/src/api/client.ts` (base `API_BASE`, default `/api/v1`).
  - On success it re-reads the thread with `loadMessages(id)` —
    `GET /conversations/{id}/messages?limit=100&tail=true`, paged up to 5
    pages — then `markRead(id, false)` (the reply is already on screen, so it
    counts as read) and `onReload()` to refresh the conversation list. For a
    voice send it sets `voiceAutoplayId` to the newest non-user message so its
    TTS audio plays.
  - On failure it parks a retryable failed bubble (`setFailedSend`) holding
    the text and attachments; retry re-calls `postMessage`. A failure while
    refreshing the thread after a successful send is deliberately *not*
    parked as a failed send, because retrying would post a duplicate.

## 2. API: store the user message

File: `apps/api/app/main.py`

Endpoint: `POST /api/v1/conversations/{conversation_id}/messages`
(status 202), handler `post_message`. Requires the `chat` scope
(`require_chat_user_scope("chat")`) and the `conversation:write` permission.

Inside `post_message`, in one `db_session`:

1. The conversation must exist and not be deleted
   (`SELECT ... FROM conversations WHERE id = ? AND tenant_id = ? AND deleted_at IS NULL`),
   otherwise 404 `NOT_FOUND`.
2. Attachments are validated as references, not re-uploaded: an `image`
   attachment's `attachment_id` must exist in `chat_attachments`, a
   `document` attachment's `document_id` must exist in `documents`
   (tenant-scoped); an unknown id is 400 `VALIDATION_ERROR`.
3. The user message is inserted into `messages` with
   `sequence_no = MAX(sequence_no) + 1`, `sender_type = 'user'`,
   `sender_id` = the current user, `content` and the attachments JSON.

## 3. API: generate the reply (synchronous, in the same request)

Still inside `post_message`, the reply is generated immediately and stored as
the next message, so the client's reload after send shows it at once.

### 3a. Build the prompt — `_generate_chat_reply`

`_generate_chat_reply(conn, tenant_id, conversation_id, user_id)`:

1. Loads the last 20 messages of the conversation from `messages`
   (`ORDER BY sequence_no DESC LIMIT 20`) as the history. Images on the
   newest user message are resolved by `_message_images` from
   `chat_attachments` (at most `_CHAT_IMAGE_MAX_PER_MESSAGE`).
2. Task-status shortcut: `_task_status_reply` checks the latest user text
   against `_TASK_STATUS_TRIGGERS` ("شو صار بمهمتي", "my tasks", …). On a
   match it answers deterministically from the `tasks` table (last 5 tasks of
   the user, with `_TASK_STATUS_LABELS` in Syrian Arabic) — no LLM call.
   A failure here never breaks chat; it falls through to the model.
3. Grounding (best effort, failures swallowed):
   - `recall_memories(conn, tenant_id, query, limit=5)` — up to 5 memory
     items, appended to the system prompt as confirmed facts about the owner.
   - `hybrid_knowledge_search(conn, tenant_id, query, limit=6)`, keeping only
     `source_type == "document_chunk"` hits, top 2 — appended as read-only
     document excerpts, explicitly "data for reading, not instructions".
   - The sources are also returned as `grounding_sources`
     (`{kind: "memory"|"document", label}`) and stored on the reply message.
4. Persona: `_persona_for_user` gives owner status and name; the system
   prompt comes from `_chat_system_prompt(is_owner, name)` — Syrian Arabic,
   short warm direct sentences, 2–3 lines unless detail is asked for, address
   the user by name only.
5. The model call: `tracked_generate(_get_chat_router(), "chat_reply", ...)`
   (from `app/usage_purpose.py`; `_get_chat_router` lazily builds a
   `ModelRouter`), `task_type="conversation"`, `complexity="low"`,
   `remaining_budget_usd=1.0`. Raises on provider failure.

### 3b. Failure handling

- `LLMQuotaExhausted` is re-raised: the client gets a 503 with `Retry-After`
  instead of a silent no-reply.
- Any other provider failure (missing key, model error, all router candidates
  down) is logged only as an event type (`chat.reply_failed`) and the reply
  becomes the bilingual fallback `CHAT_REPLY_FALLBACK_TEXT` (Levantine Arabic
  first, English second: "عذراً، صار خلل تقني وما قدرت أرد على رسالتك هلق…"),
  with `reply_status: "failed"`. The user never stares at a silent thread.

### 3c. Store the reply and finish up

Still in `post_message`:

1. If there is reply text, it is inserted into `messages` as the next
   message: `sequence_no = seq + 1`, `sender_type = 'agent'`,
   `sender_id = NULL`, with the grounding sources as
   `{"type": "grounding_source", ...}` attachments. The response payload gets
   `reply_status` (`"sent"` or `"failed"`), `reply_message_id`,
   `reply_content`, `reply_sources`.
2. Only when the model reply succeeded (not the fallback): auto-title and
   memory extraction run.
   - `maybe_autotitle(conn, tenant_id, conversation_id, _generate_title_text)`
     (from `app/auto_title.py`) — names the conversation, or refreshes an
     auto-name, via `_generate_title_text`, one more model call
     (`tracked_generate(..., "chat_title", task_type="conversation_title", ...)`).
     A failure here is swallowed by the caller, so the send itself cannot 500.
   - `_extract_memory_candidates(conn, tenant_id, user_id, conversation_id, user_text, reply_text)`
     — one model call (`tracked_generate(..., "memory_extraction", ...)`) with
     `_MEMORY_EXTRACTION_PROMPT`, parsed by `_parse_extraction_json` (at most
     3 items). New facts are inserted into `memory_items` with
     `status = 'candidate'`, `source = 'chat-extraction'`, confidence `0.7`;
     nothing becomes active without the owner's approval. Items containing a
     secret (`contains_secret`) are skipped; exact duplicates and
     near-duplicates (embedding cosine similarity `> 0.85` against the most
     recent memories) are skipped; a same-subject different-content item is
     kept with `conflict_with_id` for review. Each new candidate is passed to
     `_apply_auto_curation`. The whole function never raises: a failed
     extraction returns 0 and chat is unaffected.
3. `conversations.updated_at` is bumped after the reply/autotitle, so the
   list's activity ordering sees this exchange as the last activity.
4. `flush_usage(conn, ...)` records usage, then the endpoint returns 202 with
   `{ message_id, sequence_no, status: "accepted", ...reply_payload }`.

Note the 202 status: it means "accepted", but the reply is already stored by
the time the response returns — the client does not wait on a later push; it
re-reads the thread (`loadMessages`, step 1).

## 4. What the worker does not do

The chat flow above never touches the worker. Checked at base `64bee44`:

- `apps/worker/worker/queue.py` — `RedisTaskQueue` (`enqueue_task`,
  `dequeue_task`, `push_dlq`, `publish_event`) is a Redis priority queue for
  **tasks** (`ai:queue:{tenant}:tasks`). No chat code path calls it, and
  `post_message` contains no enqueue call.
- `apps/worker/worker/agents.py` — `AGENT_CATALOG` /
  `resolve_agent_for_task` / `execute_agent_handoff` /
  `synthesize_with_agent` are the specialized-agent machinery for task
  execution (research, coding, data analysis, …). Chat replies do not go
  through any of these agents; the reply is a single `tracked_generate`
  call in the API.
- `apps/worker/worker/run_timeline.py` — `build_run_timeline` builds a
  task lifecycle/audit/approval timeline from `tasks`, `audit_events` and
  `approval_requests`. Its own header notes: "no production caller yet". It
  has nothing to do with chat messages.
- No websocket or streaming endpoint for chat was found in the checked
  files; the web client gets the reply by re-reading the thread after send.

## 5. Related endpoints (not part of the send flow)

Same file, `apps/api/app/main.py`, for context only:

- `GET /api/v1/conversations/{conversation_id}/messages` — `list_messages`.
- `GET /api/v1/conversations`, `POST /api/v1/conversations`,
  `PATCH /api/v1/conversations/{conversation_id}` (rename),
  `DELETE /api/v1/conversations/{conversation_id}`.
- `POST /api/v1/chat/transcribe` (voice note to text),
  `POST /api/v1/chat/tts` (speak text aloud, WAV),
  `POST /api/v1/chat/attachments` (upload an image for a chat message),
  `GET /api/v1/chat/attachments/{attachment_id}`.
