# A30 API endpoints (generated)

Generated from the running FastAPI app by `scripts/gen_api_reference.py`. Do not edit by hand.
Operations: **231**. The Auth column says whether the operation declares authentication in the OpenAPI document.

## Account

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/onboarding` | Onboarding checklist status for the caller | yes |

## Admin

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/admin/accounts` | List registered accounts (lockdown allowlist only) | yes |
| DELETE | `/api/v1/admin/accounts/{user_id}` | Delete an account and its memberships (lockdown allowlist only) | yes |
| GET | `/api/v1/admin/audit-export` | Export the audit log as CSV (owner only, capped) | yes |
| GET | `/api/v1/admin/email-log` | Recent transactional email deliveries (lockdown allowlist only) | yes |
| POST | `/api/v1/admin/email-log/retry-failed` | Re-queue failed retryable deliveries, max 20 per call (owner only) | yes |
| POST | `/api/v1/admin/gmail/send` | Send an email via the owner's Gmail connection (lockdown allowlist only) | yes |
| GET | `/api/v1/admin/health` | Platform health snapshot (lockdown allowlist only) | yes |
| GET | `/api/v1/admin/invites` | List invite codes (owner only) | yes |
| POST | `/api/v1/admin/invites` | Create an invite code (owner only) | yes |
| POST | `/api/v1/admin/invites/{invite_id}/revoke` | Revoke an invite code (owner only) | yes |
| POST | `/api/v1/admin/retention/sweep` | Purge soft-deleted conversations past retention (owner only; dry-run by default) | yes |
| PATCH | `/api/v1/tenants/{tenant_id}/members/{user_id}/role` | Change a member's role (platform owner only; instant token revocation) | yes |

## Agents

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/agents/catalog` | List specialized agents catalog | yes |
| GET | `/api/v1/agents/definitions` | List agent definitions | yes |
| POST | `/api/v1/agents/definitions` | Create agent definition | yes |
| POST | `/api/v1/agents/definitions/{definition_id}/approve` | Approve agent definition | yes |
| POST | `/api/v1/agents/definitions/{definition_id}/clone` | Clone an agent definition into a new draft | yes |
| POST | `/api/v1/agents/definitions/{definition_id}/disable` | Disable an agent definition | yes |
| POST | `/api/v1/agents/definitions/{definition_id}/enable` | Enable a disabled agent definition | yes |
| GET | `/api/v1/agents/definitions/{definition_id}/evaluations` | List evaluations for an agent definition | yes |
| POST | `/api/v1/agents/definitions/{definition_id}/evaluations` | Record an evaluation for an agent definition | yes |
| GET | `/api/v1/agents/definitions/{definition_id}/resolved` | Effective limits of an agent definition after platform ceilings | yes |
| GET | `/api/v1/agents/instances` | List agent instances | yes |
| POST | `/api/v1/agents/instances` | Launch agent instance | yes |
| POST | `/api/v1/agents/instances/{instance_id}/stop` | Stop agent instance | yes |
| GET | `/api/v1/agents/messages` | List agent messages for a task | yes |
| POST | `/api/v1/agents/messages` | Post a structured agent message | yes |
| GET | `/api/v1/agents/presets` | List agent role presets | yes |
| POST | `/api/v1/agents/presets/{role}/clone` | Clone a role preset into a draft agent definition | yes |
| GET | `/api/v1/agents/supervisor/findings` | List supervisor findings | yes |
| POST | `/api/v1/agents/supervisor/findings/{finding_id}/resolve` | Resolve a supervisor finding | yes |
| POST | `/api/v1/agents/supervisor/scan` | Run the supervisor scan | yes |

## Analytics

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/analytics/config` | Public browser analytics configuration | yes |

## Approvals

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/approvals` | List approval requests | yes |
| POST | `/api/v1/approvals/{approval_id}/decision` | Approve or reject request | yes |

## Audit

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/audit/events` | List audit events | yes |
| GET | `/api/v1/audit/verify` | Verify the audit hash chain | yes |

## Auth

| Method | Path | Summary | Auth |
|---|---|---|---|
| POST | `/api/v1/auth/email-code/request` | Request a one-time email sign-in code | yes |
| POST | `/api/v1/auth/email-code/verify` | Sign in with a one-time email code | yes |
| GET | `/api/v1/auth/google/callback` | Google redirect target: sign in or sign up, then hand off to the web app | yes |
| POST | `/api/v1/auth/google/callback` | Finish Sign in with Google | yes |
| POST | `/api/v1/auth/google/exchange` | Trade the one-time Google hand-off ticket for a session | yes |
| GET | `/api/v1/auth/google/start` | Start Sign in with Google | yes |
| POST | `/api/v1/auth/logout` | Revoke session and clear cookies | no |
| POST | `/api/v1/auth/logout-all` | Sign out of all my sessions | yes |
| POST | `/api/v1/auth/password-reset/confirm` | Set a new password using a reset token | yes |
| POST | `/api/v1/auth/password-reset/request` | Request a password reset link | yes |
| POST | `/api/v1/auth/password/change` | Change my password and revoke other sessions | yes |
| POST | `/api/v1/auth/refresh` | Rotate refresh token | no |
| POST | `/api/v1/auth/register` | Register user and workspace | no |
| POST | `/api/v1/auth/register/code` | Email a verification code for invite registration | yes |
| POST | `/api/v1/auth/session` | Login and create session | no |
| GET | `/api/v1/auth/session-state` | Probe whether a session cookie verifies (always 200) | yes |
| GET | `/api/v1/auth/sessions` | List my active sessions | yes |
| DELETE | `/api/v1/auth/sessions/{session_id}` | Revoke one of my sessions | yes |
| GET | `/api/v1/me` | Current user profile and memberships | yes |

## Channels

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/channels/telegram/link` | Is a Telegram chat linked | yes |
| DELETE | `/api/v1/channels/telegram/link` | Unlink Telegram | yes |
| POST | `/api/v1/channels/telegram/link-code` | Create a one-time Telegram link code | yes |
| POST | `/api/v1/channels/telegram/webhook/{tenant_slug}` | Telegram webhook (secret header required) | yes |

## Contacts

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/contacts` | List the caller's contacts | yes |
| POST | `/api/v1/contacts` | Add a contact | yes |
| POST | `/api/v1/contacts/import` | Import contacts from CSV text (bounded) | yes |
| GET | `/api/v1/contacts/search` | Search the caller's contacts by text and tag | yes |
| GET | `/api/v1/contacts/tags` | List the caller's contact tags with counts | yes |
| PATCH | `/api/v1/contacts/{contact_id}` | Update a contact | yes |
| DELETE | `/api/v1/contacts/{contact_id}` | Delete a contact | yes |
| PUT | `/api/v1/contacts/{contact_id}/tags` | Replace a contact's tags | yes |

## Control

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/control/automation` | Automation control state for this tenant | yes |
| POST | `/api/v1/control/emergency-resume` | Resume automation after an emergency stop (owner only) | yes |
| POST | `/api/v1/control/emergency-stop` | Emergency-stop all tenant automation (owner only) | yes |

## Conversations

| Method | Path | Summary | Auth |
|---|---|---|---|
| POST | `/api/v1/chat/attachments` | Upload an image for a chat message | yes |
| GET | `/api/v1/chat/attachments/{attachment_id}` | Download a chat image | yes |
| POST | `/api/v1/chat/transcribe` | Transcribe a voice note to text | yes |
| POST | `/api/v1/chat/tts` | Speak text aloud (WAV audio) | yes |
| GET | `/api/v1/conversations` | List conversations | yes |
| POST | `/api/v1/conversations` | Create conversation | yes |
| GET | `/api/v1/conversations/search` | Search conversations by title and content | yes |
| PATCH | `/api/v1/conversations/{conversation_id}` | Rename conversation | yes |
| DELETE | `/api/v1/conversations/{conversation_id}` | Delete conversation and its messages | yes |
| GET | `/api/v1/conversations/{conversation_id}/export` | Export one conversation as Markdown or JSON | yes |
| GET | `/api/v1/conversations/{conversation_id}/messages` | List conversation messages | yes |
| POST | `/api/v1/conversations/{conversation_id}/messages` | Post message | yes |
| POST | `/api/v1/conversations/{conversation_id}/pin` | Pin or unpin a conversation | yes |
| POST | `/api/v1/conversations/{conversation_id}/read` | Mark a conversation read for the current user | yes |
| POST | `/api/v1/conversations/{conversation_id}/share-summary` | Email a summary of this conversation to myself | yes |

## Device

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/device/commands` | Device polls its queued commands (device token only) | yes |
| POST | `/api/v1/device/commands/{command_id}/result` | Device reports a command result (device token only) | yes |

## Devices

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/device-commands/allowlist` | List allowlisted device command kinds | yes |
| POST | `/api/v1/device-commands/{command_id}/decision` | Approve or reject an approval-gated command | yes |
| GET | `/api/v1/devices` | List enrolled devices | yes |
| POST | `/api/v1/devices/enroll` | Enroll device | yes |
| POST | `/api/v1/devices/pair` | Exchange a pairing code for a commands-only device token | yes |
| GET | `/api/v1/devices/pairing-status` | Pairing state per device | yes |
| GET | `/api/v1/devices/{device_id}/commands` | List commands for a device | yes |
| POST | `/api/v1/devices/{device_id}/commands` | Queue a command for a paired device | yes |
| POST | `/api/v1/devices/{device_id}/nl-plan` | Turn a plain-language request into phone commands (owner only) | yes |
| POST | `/api/v1/devices/{device_id}/pairing-code` | Create one-time device pairing code | yes |
| POST | `/api/v1/devices/{device_id}/revoke` | Revoke a device and its token | yes |

## Documents

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/document-search` | Search documents by filename and tag | yes |
| GET | `/api/v1/document-tags` | List document tags with counts | yes |
| GET | `/api/v1/documents` | List documents | yes |
| POST | `/api/v1/documents` | Register document | yes |
| POST | `/api/v1/documents/upload` | Upload, validate, and index document | yes |
| GET | `/api/v1/documents/{document_id}` | Get document status | yes |
| DELETE | `/api/v1/documents/{document_id}` | Delete document and all derived chunks/embeddings | yes |
| POST | `/api/v1/documents/{document_id}/reindex` | Re-index a document from its stored chunks | yes |
| PUT | `/api/v1/documents/{document_id}/tags` | Replace a document's tags | yes |

## Health

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/health/live` | Liveness check | no |
| GET | `/api/v1/health/ready` | Readiness check | no |
| GET | `/api/v1/livez` | Kubernetes/Docker liveness probe | yes |
| GET | `/api/v1/public/status` | Public platform status (freeze notice) | yes |
| GET | `/api/v1/readyz` | Kubernetes/Docker readiness probe | yes |

## Integrations

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/integrations` | List integrations | yes |
| POST | `/api/v1/integrations` | Connect integration | yes |
| POST | `/api/v1/integrations/callback` | Complete OAuth 2.0 callback and store encrypted tokens | yes |
| POST | `/api/v1/integrations/connect` | Start OAuth 2.0 + PKCE authorization flow | yes |
| GET | `/api/v1/integrations/google/callback` | Browser landing endpoint for the Google OAuth consent redirect | yes |
| GET | `/api/v1/integrations/providers` | List supported OAuth 2.0 providers and allowed scopes | yes |
| DELETE | `/api/v1/integrations/{integration_id}` | Revoke integration | yes |
| POST | `/api/v1/integrations/{integration_id}/revoke` | Revoke OAuth tokens and disconnect integration | yes |

## Knowledge

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/knowledge/citations` | Document passages for a question, with the full source chunk | yes |
| GET | `/api/v1/knowledge/search` | Hybrid semantic and keyword search across documents and memory | yes |

## Memory

| Method | Path | Summary | Auth |
|---|---|---|---|
| POST | `/api/v1/memory/auto-curate` | Auto-curate pending memory candidates | yes |
| GET | `/api/v1/memory/export` | Export my memory as JSON | yes |
| POST | `/api/v1/memory/import` | Import memory items from Markdown (bounded, noise-filtered) | yes |
| POST | `/api/v1/memory/items` | Create memory item | yes |
| POST | `/api/v1/memory/items/bulk-decide` | Bulk approve/reject memory items (W27) | yes |
| PATCH | `/api/v1/memory/items/{item_id}` | Update or merge memory item | yes |
| DELETE | `/api/v1/memory/items/{item_id}` | Delete memory item | yes |
| POST | `/api/v1/memory/items/{item_id}/approve` | Approve or reject memory item | yes |
| GET | `/api/v1/memory/items/{item_id}/history` | Memory item version history (supersede chain) | yes |
| POST | `/api/v1/memory/items/{item_id}/revise` | Edit a memory item by creating a superseding version | yes |
| GET | `/api/v1/memory/search` | Search memory items | yes |

## Monitoring

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/monitors` | List authorized site monitors | yes |
| POST | `/api/v1/monitors` | Authorize a site monitor | yes |
| PATCH | `/api/v1/monitors/{monitor_id}` | Enable, disable or retime a monitor | yes |
| DELETE | `/api/v1/monitors/{monitor_id}` | Delete a monitor | yes |

## Notifications

| Method | Path | Summary | Auth |
|---|---|---|---|
| POST | `/api/v1/digest/daily` | Create (or return) today's digest notification (P03) | yes |
| GET | `/api/v1/notifications` | List notifications | yes |
| GET | `/api/v1/notifications/preferences` | Get notification preferences | yes |
| PUT | `/api/v1/notifications/preferences` | Set notification preferences | yes |
| GET | `/api/v1/notifications/quiet-hours` | Get my notification quiet hours | yes |
| PUT | `/api/v1/notifications/quiet-hours` | Set my notification quiet hours | yes |
| POST | `/api/v1/notifications/read-all` | Mark all of the caller's notifications read | yes |
| GET | `/api/v1/notifications/relevance` | Read rate per notification type | yes |
| POST | `/api/v1/notifications/{notification_id}/read` | Mark notification read | yes |

## Observability

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/metrics` | Get runtime orchestration metrics | yes |
| GET | `/api/v1/metrics/prometheus` | Prometheus text exposition metrics | yes |

## Operations

| Method | Path | Summary | Auth |
|---|---|---|---|
| POST | `/api/v1/ops/backup-report` | Report a backup result (token, off by default) | yes |

## Projects

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/projects` | List projects | yes |
| POST | `/api/v1/projects` | Create project | yes |
| GET | `/api/v1/projects/{project_id}` | Get project | yes |
| PATCH | `/api/v1/projects/{project_id}` | Update project | yes |
| DELETE | `/api/v1/projects/{project_id}` | Soft-delete project | yes |

## SOC

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/soc/assets` | List authorized security monitoring assets | yes |
| POST | `/api/v1/soc/assets` | Register authorized asset with ownership/authorization proof | yes |
| DELETE | `/api/v1/soc/assets/{asset_id}` | Revoke asset monitoring authorization | yes |
| GET | `/api/v1/soc/events` | List normalized security events | yes |
| POST | `/api/v1/soc/events` | Ingest and normalize security event for authorized asset | yes |
| GET | `/api/v1/soc/incidents` | List correlated security incidents | yes |
| POST | `/api/v1/soc/incidents` | Run SOC Agent correlation on verified asset events | yes |
| POST | `/api/v1/soc/incidents/{incident_id}/propose-response` | Propose incident response action gated by human approval | yes |
| PATCH | `/api/v1/soc/incidents/{incident_id}/status` | Update security incident lifecycle status | yes |
| GET | `/api/v1/soc/playbooks` | List incident playbooks (read-only) | yes |
| POST | `/api/v1/soc/responses/{response_id}/execute` | Execute human-approved incident response action | yes |
| GET | `/api/v1/soc/rules` | List defensive detection rules | yes |
| POST | `/api/v1/soc/rules` | Create versioned detection rule | yes |

## Skills

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/skill-quota` | Daily skill run quota for the workspace | yes |
| GET | `/api/v1/skill-runs` | Skill run history with failure reasons | yes |
| GET | `/api/v1/skill-templates` | List built-in skill templates | yes |
| POST | `/api/v1/skill-templates/{key}/run` | Run a built-in skill template on the free model | yes |
| GET | `/api/v1/skills` | List skills | yes |
| POST | `/api/v1/skills` | Propose skill | yes |
| POST | `/api/v1/skills/draft` | Guided draft: build a safe draft manifest from a description (not saved) | yes |
| POST | `/api/v1/skills/from-conversation` | Draft a skill from a conversation (not saved, never published) | yes |
| POST | `/api/v1/skills/validate` | Validate a skill manifest without saving (coded errors) | yes |
| GET | `/api/v1/skills/{skill_id}` | Get skill details and manifest | yes |
| PATCH | `/api/v1/skills/{skill_id}` | Update skill manifest or disable skill | yes |
| DELETE | `/api/v1/skills/{skill_id}` | Disable/delete skill | yes |
| POST | `/api/v1/skills/{skill_id}/activate` | Approve and activate skill | yes |
| GET | `/api/v1/skills/{skill_id}/diff` | Diff two versions (or a version against the working draft) | yes |
| POST | `/api/v1/skills/{skill_id}/dry-run` | Dry-run: show what executing the skill would do, without running it | yes |
| POST | `/api/v1/skills/{skill_id}/execute` | Execute published skill inside isolated sandbox | yes |
| GET | `/api/v1/skills/{skill_id}/history` | Published version history (newest first) | yes |
| POST | `/api/v1/skills/{skill_id}/publish` | Publish tested/approved skill | yes |
| POST | `/api/v1/skills/{skill_id}/rollback` | Roll back to a previous published version (default N-1) | yes |
| GET | `/api/v1/skills/{skill_id}/runs` | List skill execution history | yes |
| POST | `/api/v1/skills/{skill_id}/test` | Run static security check and sandbox test on skill | yes |
| GET | `/api/v1/skills/{skill_id}/versions` | List versions for skill name | yes |

## Support

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/support-contact` | Support email/WhatsApp from env vars, signed-in users | yes |

## Tasks

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/dead-letter/tasks` | List dead-lettered tasks (read-only; distinct path because /tasks/{task_id} is registered first) | yes |
| GET | `/api/v1/task-templates` | List task templates | yes |
| POST | `/api/v1/task-templates` | Save a task template | yes |
| DELETE | `/api/v1/task-templates/{template_id}` | Delete a task template | yes |
| GET | `/api/v1/tasks` | List tasks | yes |
| POST | `/api/v1/tasks` | Create task | yes |
| POST | `/api/v1/tasks/plan` | Parse natural-language intent and generate execution plan | yes |
| POST | `/api/v1/tasks/{parent_id}/approve-plan` | Approve a plan so its first child can run | yes |
| POST | `/api/v1/tasks/{parent_id}/cancel-plan` | Cancel every non-terminal child of a plan | yes |
| POST | `/api/v1/tasks/{parent_id}/children` | Create a child task under a plan | yes |
| POST | `/api/v1/tasks/{parent_id}/reject-plan` | Reject a plan awaiting approval (cancels it) | yes |
| GET | `/api/v1/tasks/{task_id}` | Get task details | yes |
| PATCH | `/api/v1/tasks/{task_id}` | Edit a task that has not started (title, priority, note) | yes |
| DELETE | `/api/v1/tasks/{task_id}` | Delete a task that is not running (owner) | yes |
| POST | `/api/v1/tasks/{task_id}/cancel` | Cancel task | yes |
| GET | `/api/v1/tasks/{task_id}/comments` | List task comments (P06) | yes |
| POST | `/api/v1/tasks/{task_id}/comments` | Add a task comment (P06) | yes |
| DELETE | `/api/v1/tasks/{task_id}/comments/{comment_id}` | Delete own task comment (P06) | yes |
| POST | `/api/v1/tasks/{task_id}/complete` | Mark a task that has not started as done by the owner | yes |
| POST | `/api/v1/tasks/{task_id}/handoff` | Inject a completed task's result into another task's input | yes |
| POST | `/api/v1/tasks/{task_id}/retry` | Retry a failed/expired/cancelled task | yes |
| POST | `/api/v1/tasks/{task_id}/review` | Review a child task's result (score, verdict, one bounded retry) | yes |
| GET | `/api/v1/tasks/{task_id}/reviews` | Review history of a child task | yes |
| POST | `/api/v1/tasks/{task_id}/run` | Start a pending task now (gate-aware) | yes |
| GET | `/api/v1/tasks/{task_id}/timeline` | Task event timeline incl. cancel reason (P07) | yes |
| GET | `/api/v1/tasks/{task_id}/tree` | Parent/child task view with budget rollup | yes |

## Tools

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/tools` | List registered tools and JSON schemas | yes |

## Usage

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/budgets` | Get tenant budget limits and current actual spend | yes |
| PUT | `/api/v1/budgets` | Update tenant daily and monthly budget limits | yes |
| GET | `/api/v1/opportunities` | List saved opportunity sheets | yes |
| POST | `/api/v1/opportunities` | Score and save an opportunity sheet | yes |
| POST | `/api/v1/opportunities/score` | Advisory opportunity score from caller estimates (stores nothing) | yes |
| DELETE | `/api/v1/opportunities/{sheet_id}` | Delete a saved opportunity sheet | yes |
| GET | `/api/v1/usage` | Get usage and cost records | yes |
| GET | `/api/v1/usage/forecast` | Advisory month-end cost forecast | yes |
| GET | `/api/v1/usage/outlook` | Advisory per provider/model spend outlook | yes |
| GET | `/api/v1/usage/series` | Daily (last 30 days) and monthly (last 6 months) actual spend | yes |

## Users

| Method | Path | Summary | Auth |
|---|---|---|---|
| GET | `/api/v1/users/me/preferences` | My server-persisted preferences (W29/P14) | yes |
| PUT | `/api/v1/users/me/preferences` | Set one preference (W29/P14) | yes |
