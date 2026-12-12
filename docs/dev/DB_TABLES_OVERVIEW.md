# Database Tables Overview

One paragraph per table in the PostgreSQL database, as created by the migrations in `migrations/versions/` (39 migrations, `0001`–`0039`, a single linear chain: each migration's `down_revision` points at the previous one). The base schema lives in `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql`, loaded by migration `0001`. Almost every table carries `tenant_id`, and migration `0002` turns on forced row-level security (RLS) for the tenant tables listed there, so the app role only sees rows of its own tenant. Column names below are the real ones; where a later migration added a column, that migration is named. This page describes the schema as written in the migrations, not a live database dump.

## tenants

One row per workspace tenant: `slug`, `name`, `plan`, `status`, plus `created_at`/`updated_at`. Everything else hangs off a tenant through `tenant_id`. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (migration `0001`).

## users

One row per person: `email`, `display_name`, `password_hash`, `token_version`, `mfa_enabled`, `status`. Later additions: `token_version` made explicit by migration `0011` (bumping it invalidates issued access tokens), `google_sub` by `0012` (Google sign-in, unique when present), and `access_tier` by `0022` (`chat_user`, `subscriber`, or `super_admin`, default `chat_user`). Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`); `migrations/versions/0011_user_token_version.py`, `0012_google_signin.py`, `0022_access_tier.py`.

## tenant_memberships

Links a user to a tenant with a `role` and a `status`; this is what makes a user a member of a workspace. Migration `0009` enables forced RLS on it with tenant-isolation and self-read policies. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`); `migrations/versions/0009_tenant_membership_rls.py`.

## projects

A project inside a tenant: `tenant_id`, `owner_id`, a short `key`, `name`, `description`, `status`. Agents, tasks, conversations, documents and tool connections can belong to a project. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`).

## agent_definitions

The approved blueprint of an agent: `tenant_id`, `project_id`, `key`, `name`, `version`, `status`, `profile`, `capabilities`, `policies`, `max_autonomy_level`, and who approved it (`approved_by`, `approved_at`, `review_note`). Agent instances are created from a definition at a fixed version. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`).

## agent_instances

A running (or past) instance of an agent definition: `definition_id` plus `definition_version`, `state`, `autonomy_level`, `config`, `last_heartbeat_at`, and `operation_id`. Instances are what actually execute tasks. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`).

## tasks

The unit of work: `tenant_id`, `project_id`, `parent_task_id` (sub-tasks), `assigned_instance_id`, `created_by`, `title`, `task_type`, `priority`, `status`, `input`, `result`, `error_detail`, budget and cost fields, `deadline_at`, and start/complete timestamps. Later migrations added `plan_json`, `attempt_count`, `cancel_requested_at` (`0002`); locking columns `locked_by`, `locked_at`, `lock_expires_at`, `max_attempts` (default 3), `next_retry_at` (`0003`). Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`); `migrations/versions/0002_p1_rls_and_core_tables.py`, `0003_p2_orchestration_locks.py`.

## task_dependencies

A directed edge between two tasks: `tenant_id`, `task_id`, `depends_on_task_id`, `dependency_type`. A task with an unmet dependency is not claimable yet. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`).

## conversations

A chat thread: `tenant_id`, `project_id`, `title`, `created_by`. Later additions: `pinned` and `deleted_at` (soft delete) from migration `0035`. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`); `migrations/versions/0035_conversation_state.py`.

## messages

One message in a conversation: `tenant_id`, `conversation_id`, `sequence_no` (ordering inside the conversation), `sender_type`, `sender_id`, `content`, `attachments`. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`).

## memory_items

A stored memory: `tenant_id`, `project_id`, `subject`, `memory_type`, `status`, `content`, `sensitivity`, `confidence`, `source`, `provenance`, `supersedes_id`, `embedding`, `expires_at`. Migration `0004` added `owner_user_id`, `category` (`preference`, `fact`, `project_context`, `instruction`, `reference`), `embedding_model`, and `conflict_with_id`; migration `0033` added `pinned`. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`); `migrations/versions/0004_p3_memory_and_knowledge.py`, `0033_memory_pin.py`.

## tool_connections

A connected third-party tool for a tenant/project: `provider`, `name`, `credential_ref` (a reference to the credential, not the credential itself), `scopes`, `status`, `last_rotated_at`. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`).

## approval_requests

A request for a human to approve a risky agent action: `tenant_id`, `project_id`, `task_id`, `agent_instance_id`, `action_type`, `risk_level`, `payload` and its `payload_hash`, `reason`, `status`, decision fields (`decision_reason`, `decided_by`, `decided_at`), `expires_at`. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`).

## audit_events

The append-only audit log: `tenant_id`, `actor_type`, `actor_id`, `action`, `resource_type`, `resource_id`, `outcome`, `correlation_id`, `trace_id`, `metadata`, `occurred_at`. Migration `0001` also creates a `prevent_audit_mutation()` guard, so audit rows are not meant to be edited after the fact. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`).

## outbox_events

The transactional outbox for events waiting to be published: `tenant_id`, `event_type`, `aggregate_type`, `aggregate_id`, `aggregate_version`, `correlation_id`, `payload`, `attempts`, `next_attempt_at`, `published_at`, `last_error`. Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`).

## idempotency_records

Lets a retried request return the first response instead of running twice: `tenant_id`, `idempotency_key`, `method`, `path`, `request_hash`, `response_status`, `response_body`, `expires_at`. Expired rows are swept by the credential sweep (see `refresh_tokens` below). Source: `migrations/sql/AI_PostgreSQL_Schema_v2_0.sql` (`0001`); `apps/api/app/services/credential_sweep.py`.

## refresh_tokens

Rotatable session tokens: `tenant_id`, `user_id`, `token_hash` (only the hash is stored), `family_id`, `device_id`, `expires_at`, `revoked_at`, `replaced_by_id` (rotation chain). Expired rows are swept daily by the worker (`apps/worker/worker/main.py`, interval 86400 seconds, via `apps/api/app/services/credential_sweep.py`, which only deletes rows expired more than a safety margin of 14 days by default). Source: `migrations/versions/0002_p1_rls_and_core_tables.py`.

## devices

Registered devices (Android, web, desktop): `tenant_id`, `user_id`, `platform`, `device_name`, `model`, `os_version`, `capabilities` (JSON), `shizuku_available`, `status` (`active`, `revoked`, `offline`), `last_seen_at`. Source: `migrations/versions/0002_p1_rls_and_core_tables.py`.

## documents

An uploaded document in the knowledge base: `tenant_id`, `project_id`, `owner_id`, `filename`, `storage_key`, `mime_type`, `size_bytes`, `checksum`, `status` (`pending`, `processing`, `indexed`, `failed`, `deleted`). Migration `0004` added `progress_pct`, `page_count`, `error_detail`, `retention_until`. Source: `migrations/versions/0002_p1_rls_and_core_tables.py`, `0004_p3_memory_and_knowledge.py`.

## document_chunks

One searchable chunk of a document: `tenant_id`, `document_id`, `chunk_index`, `content`, `embedding` (vector of 1536 dimensions), `metadata`. Migration `0004` added `page_number`, `section_title`, `embedding_model`, `embedding_dim`, and a full-text `tsv` column, plus HNSW and GIN indexes for vector and text search. Source: `migrations/versions/0002_p1_rls_and_core_tables.py`, `0004_p3_memory_and_knowledge.py`.

## skills

The skill registry: `tenant_id`, `name`, `version`, `description`, `manifest` (JSON), `checksum`, `risk_level` (`low`, `medium`, `high`, `critical`), `approval_status` (`draft`, `tested`, `approved`, `rejected`, `deprecated`), `approved_by`, `approved_at`, `created_by`. Version history lives in `skill_versions`. Source: `migrations/versions/0002_p1_rls_and_core_tables.py`.

## notifications

A notification for a user: `tenant_id`, `user_id`, `notification_type`, `title`, `body`, `payload`, `read_at` (null means unread). Per-type on/off switches live in `notification_prefs`. Source: `migrations/versions/0002_p1_rls_and_core_tables.py`.

## usage_records

One metered usage line: `tenant_id`, `user_id`, `project_id`, `task_id`, `provider`, `model`, `tokens_in`, `tokens_out`, `cost_usd`. This is the raw data behind budget checks and usage reports. Source: `migrations/versions/0002_p1_rls_and_core_tables.py`.

## tenant_budgets

Spending limits for a tenant: `daily_limit_usd`, `monthly_limit_usd`, `warn_threshold_pct`, `critical_threshold_pct`. Source: `migrations/versions/0005_p4_budget_and_quotas.py`.

## skill_runs

One execution of a skill: `tenant_id`, `skill_id`, `version`, `triggered_by`, `status`, `input_json`, `output_json`, `error_detail`, `duration_ms`, `cost_usd`, `sandbox_runtime`. Source: `migrations/versions/0006_p7_skills_sandbox_oauth.py`.

## oauth_states

Short-lived OAuth flow state: `tenant_id`, `user_id`, `provider`, `state_hash`, `code_verifier_enc`, `nonce`, `redirect_uri`, `scopes`, `expires_at`, `used_at`. Expired rows are swept daily with the credential sweep. Source: `migrations/versions/0006_p7_skills_sandbox_oauth.py`; `apps/api/app/services/credential_sweep.py`.

## oauth_tokens

Stored OAuth tokens for a connection: `tenant_id`, `user_id`, `connection_id`, `provider`, `access_token_enc`, `refresh_token_enc`, `scopes`, `expires_at`, `rotated_at`, `revoked_at`. Only encrypted forms are stored here. Source: `migrations/versions/0006_p7_skills_sandbox_oauth.py`.

## authorized_assets

Assets the owner has explicitly authorized the system to act on: `tenant_id`, `asset_type`, `identifier`, `display_name`, `owner_id`, `authorization_proof`, `scope_notes`, `status`, `authorized_until`. This is the defensive-security allowlist of what may be touched. Source: `migrations/versions/0007_p8_defensive_soc.py`.

## detection_rules

A security detection rule: `tenant_id`, `rule_key`, `name`, `version`, `severity`, `mitre_tactic`, `mitre_technique`, `condition_json`, `enabled`. Matching events become `security_events`. Source: `migrations/versions/0007_p8_defensive_soc.py`.

## security_events

One observed security signal: `tenant_id`, `asset_id`, `user_id`, `session_id`, `source`, `event_type`, `severity`, MITRE tactic/technique, `raw_summary`, `normalized_json`, `occurred_at`. Source: `migrations/versions/0007_p8_defensive_soc.py`.

## security_incidents

A grouped security incident: `tenant_id`, `asset_id`, `title`, `severity`, `status`, `summary`, `evidence_event_ids`, `timeline_json`, `response_plan_json`, `executive_brief`. Responses to it live in `incident_responses`. Source: `migrations/versions/0007_p8_defensive_soc.py`.

## incident_responses

One response action taken on an incident: `tenant_id`, `incident_id`, `action_type`, `target_ref`, `status`, `approval_id` (the approval request that authorized it, if any), `executed_by`, `executed_at`, `result_json`. Source: `migrations/versions/0007_p8_defensive_soc.py`.

## password_reset_tokens

A one-time password-reset token: `user_id`, `token_hash` (only the hash is stored), `expires_at`, `used_at`. Expired rows are swept daily with the credential sweep. Source: `migrations/versions/0010_password_reset_tokens.py`; `apps/api/app/services/credential_sweep.py`.

## email_login_codes

A one-time email login code: `email`, `code_hash`, `attempts`, `expires_at`, `consumed_at`. Expired rows are swept daily with the credential sweep. Source: `migrations/versions/0013_email_login_codes.py`; `apps/api/app/services/credential_sweep.py`.

## invite_codes

An invite code: `code_hash`, `note`, `max_uses`, `uses`, `expires_at`, `revoked_at`, `created_by`. Migration `0032` adds the invite tier (not read in detail here). Source: `migrations/versions/0014_invite_codes.py`, `0032_invite_tier.py`.

## mail_deliveries

One sent email: `recipient`, `kind`, `channel`, `status`, `error`. This is the record of outbound mail, used to check what was actually delivered. Source: `migrations/versions/0015_mail_deliveries.py`.

## contacts

A contact belonging to a user: `user_id`, `name`, `email`, `phone`, `notes`. Tags live in `contact_tags`. Migration `0036` enables RLS on it. Source: `migrations/versions/0016_contacts.py`, `0036_contacts_rls.py`.

## chat_attachments

A file attached to a chat message: `tenant_id`, `user_id`, `filename`, `mime_type`, `size_bytes`, `data_base64`. Migration `0018` adjusts its RLS. Source: `migrations/versions/0017_chat_attachments.py`, `0018_chat_attachments_rls.py`.

## conversation_reads

Read position per user per conversation: `tenant_id`, `user_id`, `conversation_id`, `last_read_at`. Source: `migrations/versions/0019_conversation_reads.py`.

## device_pairing_codes

A short-lived code used to pair a phone: `tenant_id`, `device_id`, `code_hash`, `created_by`, `expires_at`, `used_at`. Source: `migrations/versions/0023_device_pairing.py`.

## device_tokens

A token a paired device uses to authenticate: `tenant_id`, `device_id`, `token_hash`, `scope`, `created_at`, `last_used_at`, `revoked_at`. Source: `migrations/versions/0023_device_pairing.py`.

## device_commands

A command queued for a phone: `tenant_id`, `device_id`, `kind`, `payload`, `status`, `result`, `created_by`, `delivered_at`, `completed_at`. Migration `0024` added `timeout_seconds` (default 120), `expires_at`, and the approval decision fields (`decision_by`, `decision_at`, `decision_reason`); status can be `pending_approval`, `queued`, `delivered`, `done`, `failed`, `expired`, or `rejected`. Only the 17 kinds in the server allowlist can be queued (`apps/api/app/device_command_policy.py`: `COMMAND_ALLOWLIST` — 13 original kinds plus `device.vibrate`, `device.clipboard_set`, `device.open_url`, `device.ring`). Source: `migrations/versions/0023_device_pairing.py`, `0024_device_command_policy.py`.

## skill_versions

Version history of a skill: `tenant_id`, `skill_id`, `version_no`, `manifest`, `description`, `note`, `created_by`. The current version is the one named on `skills`. Source: `migrations/versions/0025_skill_versions.py`.

## notification_prefs

Per-user, per-type notification switches: `tenant_id`, `user_id`, `notification_type`, `enabled`. Source: `migrations/versions/0026_notification_prefs.py`.

## contact_tags

A tag on a contact: `contact_id`, `user_id`, `tag`. Source: `migrations/versions/0027_contact_tags.py`.

## document_tags

A tag on a document: `document_id`, `tenant_id`, `tag`. Source: `migrations/versions/0028_document_tags.py`.

## task_reviews

A review of a finished task attempt: `tenant_id`, `task_id`, `parent_task_id`, `attempt`, `score`, `verdict`, `reasons`, `heuristic`, `retried`, `final_state`, `result_excerpt`, `created_by`. Source: `migrations/versions/0029_task_reviews.py`.

## plan_gates

A gate on a plan (a parent task waiting for a go/no-go decision): `tenant_id`, `parent_task_id`, `state`, `requested_by`, `decided_by`, `decided_at`, `reason`. Source: `migrations/versions/0030_plan_gate.py`.

## task_templates

A reusable task template: `tenant_id`, `created_by`, `name`, `title`, `task_type`, `priority`, `input`. Source: `migrations/versions/0031_task_templates.py`.

## task_comments

A comment on a task: `tenant_id`, `task_id`, `author_id`, `body`. Source: `migrations/versions/0034_task_collab.py`.

## user_settings

Free-form per-user settings: `user_id`, `tenant_id`, `key`, `value`. Source: `migrations/versions/0034_task_collab.py`.

## agent_evaluations

One scored evaluation of an agent definition version: `tenant_id`, `definition_id`, `definition_version`, `suite`, `score`, `passed`, `evidence`, `created_by`. Source: `migrations/versions/0037_agent_registry_m7.py`.

## agent_messages

A message between agent instances: `tenant_id`, `task_id`, `correlation_id`, `sender_instance_id`, `recipient_instance_id`, `kind`, `payload`, `confidence`. Source: `migrations/versions/0037_agent_registry_m7.py`.

## supervisor_findings

A finding raised by a supervisor agent: `tenant_id`, `task_id`, `kind`, `detail`, `created_at`, `resolved_at`. Source: `migrations/versions/0037_agent_registry_m7.py`.

## Migrations that add no table

Migrations `0008` (creates the non-owner app role `ai_app_user`), `0009` (RLS on `tenant_memberships`), `0011` (column only), `0012` (column only), `0018` (RLS on `chat_attachments`), `0020` (scrubs secret detail from error fields), `0021`, `0038`, `0039` (indexes only), `0022` (column only), `0024` (columns only), `0033` (column only), `0035` (columns only), and `0036` (RLS on `contacts`) create no new table; they are listed here so the count of 54 tables above can be checked against the 39 migrations. Source: the migration files named.
