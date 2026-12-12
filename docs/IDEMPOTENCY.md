# Idempotency-Key behavior per endpoint (B132 audit, 2026-12-05, base f4f32bf8; B132-followup added POST /memory/items)

## What the key does where it is honored

Four create endpoints read the `Idempotency-Key` header (`apps/api/app/main.py`: `create_project` line ~2043, `create_agent_instance` ~2366, `create_task` ~2527, `create_memory_item` ~3877):

- Records live in `idempotency_records`, UNIQUE on `(tenant_id, idempotency_key)` (`db.py:285-296`).
- Same key + identical payload: the recorded response (original status + body) is replayed; nothing is created twice.
- Same key + different payload: `409 CONFLICT` (`Idempotency-Key reused with different payload`).
- Records expire after 24 hours (`utc_after(24)` in `save_idempotency_record`, `helpers.py`); expired records are deleted on read and neither replay nor block (`get_idempotency_record`).
- No key: every call executes normally.
- Tests: `tests/unit/test_wave7_task_create_idempotency.py` (S31, tasks), `tests/unit/test_idempotency_create_replay_b132.py` (projects), `tests/unit/test_memory_items_idempotency_b132f.py` (memory items), `test_idempotency_expiry*.py`, `test_idempotency_key_length.py`. `POST /agents/instances` shares the identical replay code path.
- `POST /memory/items` notes (B132-followup): the lookup runs in a short read before the embedding call so a replay stays cheap, and the record is saved inside the create transaction. The `200 duplicate: true` content-dedup path is NOT recorded — a retry of it naturally dedups again. The header is checked before the dedup path, so a recorded replay wins and returns the original response.

## CORS vs reality

`main.py:269` advertises `Idempotency-Key` in `Access-Control-Allow-Headers` for every route. The header is ACCEPTED everywhere but HONORED only on the four endpoints above; elsewhere it is silently ignored.

## Web client parity (resolved 2026-12-05, B132-followup)

The web app sends `Idempotency-Key` on four create calls (`newIdempotencyKey`, `apps/web/src/api/client.ts:366`): `POST /projects` (`CoreScreens.tsx:53`), `POST /tasks` (`CoreScreens.tsx:583`), and `POST /memory/items` from `KnowledgeAndGovernanceScreens.tsx:178` and `wave8/QuickCapture.tsx:80`. All four are now honored server-side; the earlier `/memory/items` gap (key ignored, retried quick capture with edited content created a second item) is closed.

## Per-endpoint table (all 96 POST routes in openapi.yaml)

Evidence levels: code read (handler inspected), scan (handler body scanned for 409/already/duplicate guards). DELETE/PATCH/PUT routes are out of scope for this audit (repeat DELETE is a 404; same-body PATCH re-applies the same state).

| Endpoint | Behavior on retried identical call |
|---|---|
| `POST /api/v1/admin/email-log/retry-failed` | No key; no repeat guard found in handler scan |
| `POST /api/v1/admin/gmail/send` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/admin/invites` | No key; no repeat guard found in handler scan |
| `POST /api/v1/admin/invites/{invite_id}/revoke` | No key; no repeat guard found in handler scan |
| `POST /api/v1/agents/definitions` | No key; no repeat guard found in handler scan |
| `POST /api/v1/agents/presets/{role}/clone` | No key; no repeat guard found in handler scan |
| `POST /api/v1/agents/definitions/{definition_id}/approve` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/agents/instances` | Key honored (replay / 409) |
| `POST /api/v1/agents/instances/{instance_id}/stop` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/approvals/{approval_id}/decision` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/auth/email-code/request` | No key; no repeat guard found in handler scan |
| `POST /api/v1/auth/email-code/verify` | No key; no repeat guard found in handler scan |
| `POST /api/v1/auth/google/callback` | No key; no repeat guard found in handler scan |
| `POST /api/v1/auth/google/exchange` | No key; no repeat guard found in handler scan |
| `POST /api/v1/auth/logout` | No key; no repeat guard found in handler scan |
| `POST /api/v1/auth/password-reset/confirm` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/auth/password-reset/request` | No key; no repeat guard found in handler scan |
| `POST /api/v1/auth/refresh` | No key; no repeat guard found in handler scan |
| `POST /api/v1/auth/register` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/auth/register/code` | No key; no repeat guard found in handler scan |
| `POST /api/v1/auth/session` | No key; no repeat guard found in handler scan |
| `POST /api/v1/chat/transcribe` | No key; no repeat guard found in handler scan |
| `POST /api/v1/chat/tts` | No key; no repeat guard found in handler scan |
| `POST /api/v1/contacts` | No key; no repeat guard found in handler scan |
| `POST /api/v1/conversations` | No key; no repeat guard found in handler scan |
| `POST /api/v1/conversations/{conversation_id}/read` | No key; no repeat guard found in handler scan |
| `POST /api/v1/conversations/{conversation_id}/messages` | No key, no dedup (code read): a retried send inserts a second message |
| `POST /api/v1/device-commands/{command_id}/decision` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/devices/enroll` | No key; no repeat guard found in handler scan |
| `POST /api/v1/devices/{device_id}/pairing-code` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/devices/pair` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/devices/{device_id}/revoke` | No key; no repeat guard found in handler scan |
| `POST /api/v1/devices/{device_id}/commands` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/device/commands/{command_id}/result` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/documents` | No key; no repeat guard found in handler scan |
| `POST /api/v1/documents/upload` | No key; no repeat guard found in handler scan |
| `POST /api/v1/integrations` | No key; no repeat guard found in handler scan |
| `POST /api/v1/integrations/callback` | No key; no repeat guard found in handler scan |
| `POST /api/v1/integrations/connect` | No key; no repeat guard found in handler scan |
| `POST /api/v1/integrations/{integration_id}/revoke` | No key; no repeat guard found in handler scan |
| `POST /api/v1/memory/auto-curate` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/memory/items` | Key honored (replay / 409; B132-followup; `duplicate: true` 200 path unrecorded by design) |
| `POST /api/v1/memory/items/{item_id}/approve` | No key; no repeat guard found in handler scan |
| `POST /api/v1/memory/items/{item_id}/revise` | No key; no repeat guard found in handler scan |
| `POST /api/v1/agents/definitions/{definition_id}/clone` | No key; no repeat guard found in handler scan |
| `POST /api/v1/auth/logout-all` | No key; no repeat guard found in handler scan |
| `POST /api/v1/auth/password/change` | No key; no repeat guard found in handler scan |
| `POST /api/v1/agents/definitions/{definition_id}/disable` | No key; no repeat guard found in handler scan |
| `POST /api/v1/agents/definitions/{definition_id}/enable` | No key; no repeat guard found in handler scan |
| `POST /api/v1/agents/definitions/{definition_id}/evaluations` | No key; no repeat guard found in handler scan |
| `POST /api/v1/agents/messages` | No key; no repeat guard found in handler scan |
| `POST /api/v1/agents/supervisor/scan` | No key; no repeat guard found in handler scan |
| `POST /api/v1/agents/supervisor/findings/{finding_id}/resolve` | No key; no repeat guard found in handler scan |
| `POST /api/v1/ops/backup-report` | No key; no repeat guard found in handler scan |
| `POST /api/v1/notifications/read-all` | No key; no repeat guard found in handler scan |
| `POST /api/v1/notifications/{notification_id}/read` | No key; no repeat guard found in handler scan |
| `POST /api/v1/projects` | Key honored (replay / 409) |
| `POST /api/v1/skill-templates/{key}/run` | No key; no repeat guard found in handler scan |
| `POST /api/v1/skills` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/skills/draft` | No key; no repeat guard found in handler scan |
| `POST /api/v1/skills/from-conversation` | No key; no repeat guard found in handler scan |
| `POST /api/v1/skills/validate` | No key; no repeat guard found in handler scan |
| `POST /api/v1/skills/{skill_id}/activate` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/skills/{skill_id}/dry-run` | No key; no repeat guard found in handler scan |
| `POST /api/v1/skills/{skill_id}/execute` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/skills/{skill_id}/publish` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/skills/{skill_id}/rollback` | No key; no repeat guard found in handler scan |
| `POST /api/v1/skills/{skill_id}/test` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/soc/assets` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/soc/events` | No key; no repeat guard found in handler scan |
| `POST /api/v1/soc/incidents` | No key; no repeat guard found in handler scan |
| `POST /api/v1/soc/incidents/{incident_id}/propose-response` | No key; no repeat guard found in handler scan |
| `POST /api/v1/soc/responses/{response_id}/execute` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/soc/rules` | No key; no repeat guard found in handler scan |
| `POST /api/v1/task-templates` | No key; no repeat guard found in handler scan |
| `POST /api/v1/tasks` | Key honored (replay / 409) |
| `POST /api/v1/tasks/plan` | No key; no repeat guard found in handler scan |
| `POST /api/v1/tasks/{task_id}/cancel` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/tasks/{task_id}/retry` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/tasks/{parent_id}/children` | No key; no repeat guard found in handler scan |
| `POST /api/v1/tasks/{task_id}/handoff` | No key; no repeat guard found in handler scan |
| `POST /api/v1/tasks/{task_id}/review` | No key; no repeat guard found in handler scan |
| `POST /api/v1/tasks/{parent_id}/cancel-plan` | No key; no repeat guard found in handler scan |
| `POST /api/v1/tasks/{parent_id}/approve-plan` | No key; no repeat guard found in handler scan |
| `POST /api/v1/tasks/{parent_id}/reject-plan` | No key; no repeat guard found in handler scan |
| `POST /api/v1/tasks/{task_id}/run` | No key; no repeat guard found in handler scan |
| `POST /api/v1/chat/attachments` | No key; no repeat guard found in handler scan |
| `POST /api/v1/contacts/import` | No key; no repeat guard found in handler scan |
| `POST /api/v1/conversations/{conversation_id}/pin` | No key; no repeat guard found in handler scan |
| `POST /api/v1/documents/{document_id}/reindex` | No key; no repeat guard found in handler scan |
| `POST /api/v1/tasks/{task_id}/comments` | No key; no repeat guard found in handler scan |
| `POST /api/v1/admin/retention/sweep` | No key; no repeat guard found in handler scan |
| `POST /api/v1/conversations/{conversation_id}/share-summary` | No key; no repeat guard found in handler scan |
| `POST /api/v1/memory/import` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/memory/items/bulk-decide` | No key; handler has a repeat guard (409/already branch, scan-verified) |
| `POST /api/v1/digest/daily` | No key; handler has a repeat guard (409/already branch, scan-verified) |
