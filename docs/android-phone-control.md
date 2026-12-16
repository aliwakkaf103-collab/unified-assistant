# Android phone control (op 15, Android side)

Status (updated 2026-12-03 ~23:10): app v2.1.0 (3) installs and launches on a Firebase Pixel 5 (API 30) and the site renders in its WebView after the build-target fix (Robo run 4); phone-control itself (pairing, commands) is NOT tested on a device. Original note: built locally. 30 JVM unit tests pass and `assembleDebug` produces a debug APK (2026-12-03, JDK 17, Android SDK 35, Gradle 8.9; version 2.0.0, package com.a30.executive). NOT run on a real phone, NOT live-probed. The GitHub Actions workflow could not start (account-level failure, every workflow in the repo fails in 3-4 s), so the build was done outside CI.

## Flow
1. Web UI: enroll the device, then create a pairing code (`POST /api/v1/devices/{id}/pairing-code`).
   The code is one-time and valid 10 minutes.
2. App, Settings screen (edge ⋯ menu → "الإعدادات والتحكم بالهاتف"), "Phone control" section: enter the workspace slug and the code. The app calls
   `POST {API_BASE_URL}devices/pair` with `{tenant_slug, code}`. On 200 it stores `data.device_token`
   in EncryptedSharedPreferences (file `a30_device_pairing`). The token is never shown or logged.
3. Start: a foreground service polls `GET device/commands` with `Authorization: Bearer dvt.*`
   every 15 s (never faster). Errors back off 30 s, 60 s, ... up to 5 min. A 401 clears the token and stops.
4. Each command is run by the safe executor and answered with
   `POST device/commands/{id}/result` `{status: done|failed, result: {...}}`.

## Executed kinds (exactly seven)
| kind | payload | notes |
|---|---|---|
| `device.open_app` | `{"package": "com.x.y"}` | launch intent for an installed package only. Android 10+ blocks background launches, so a tap-to-open notification is also posted. |
| `device.notify` | `{"title"?: str<=80, "text": str<=300}` | needs notification permission |
| `device.torch` | `{"on": true|false}` | needs a flash unit |
| `device.vibrate` | `{"ms": int 1..2000}` | needs a vibrator |
| `device.clipboard_set` | `{"text": str<=300}` | text is never echoed in the ack |
| `device.open_url` | `{"url": "https://..."}` | https only, host required, no user:pass, no whitespace, <=2000 chars. javascript:, intent:, file:, content:, http: are refused on the server and again on the phone. Like open_app, a tap-to-open notification is also posted. |
| `device.ring` | `{"seconds"?: int 1..20}` (default 20) | find my phone: alarm sound at max alarm volume, hard stop after `seconds`, then the alarm volume is restored. If the app process dies mid-ring the volume is not restored. |

Anything else (messages.*, calls.*, payments.*, device.ping, unknown) is never executed. It is acked
`failed` with `result.error = "refused:not_supported_on_device"` (the server only accepts done or failed).
Note: `device.ping`, `device.sync`, `device.locate`, `notifications.read` and the approval-gated
messages/calls/payments kinds are allowlisted on the server and can be queued (see Server side); the Android
executor still refuses them with `refused:not_supported_on_device` — they are never executed on the phone.
Unknown kinds never reach the device at all: the server rejects them with 400 `COMMAND_NOT_ALLOWED`.

## Server side
Closed. `apps/api/app/device_command_policy.py` COMMAND_ALLOWLIST lists 17 kinds, each marked
`"implemented": "yes"` or `"no"` since 2026-12-06: the seven the Android executor runs (`device.open_app`,
`device.notify`, `device.torch`, `device.vibrate`, `device.clipboard_set`,
`device.open_url`, `device.ring`, all risk low, implemented yes) plus `device.ping`, `device.sync`, `device.locate` (risk low),
`notifications.read` (risk medium), and the approval-gated `messages.read`, `messages.send`, `calls.place`,
`calls.end`, `payments.initiate`, `payments.status` (risk sensitive). `validate_command_payload` checks the
payloads of the seven executor kinds (package name, notify text/title limits, torch `on` boolean, vibrate ms,
clipboard text, https-only url, ring seconds) and returns no error for the other kinds; it runs before a command
is queued in `device_pairing.py` (`queue_command`). Unknown kinds are rejected with 400 `COMMAND_NOT_ALLOWED`,
and messages/calls/payments kinds wait in `pending_approval` until approved in the web UI (`decide_command` in
`device_command_policy.py`) — they never reach the device before approval. Covered by
`tests/unit/test_device_command_policy_op13_14.py`. The four newest kinds (vibrate, clipboard_set, open_url, ring) are unit-tested, not tested on device.

## Tests
`cd apps/android && gradle testDebugUnitTest` (JDK 17, Android SDK 35).


## Signed commands (server side, 2026-12-06)

The server can sign each queued command with Ed25519 (`apps/api/app/device_signing.py`, column `device_commands.signature`, migration 0042). It is off until `A30_DEVICE_SIGNING_KEY` is set. When on, the pairing reply returns `signing_public_key` and polled commands carry `signature` and `signature_alg`. The signed bytes are canonical JSON (sorted keys, no spaces) of `v`, `tenant_id`, `device_id`, `command_id`, `kind`, `payload`, `created_at`. `expires_at` is not signed because approval restarts it. Android side (2026-12-06): `phonecontrol/CommandSignature.kt` (BouncyCastle Ed25519) verifies the signature; `DevicePoller` pins `signing_public_key` from the pairing reply (stored in the encrypted device file) and, once a key is pinned, never runs an unsigned or badly signed command (it posts `failed` with `refused:bad_signature`). A phone paired before the key existed has no pinned key and behaves as before; re-pair after the key is set. Status: server and Android JVM unit tests only (5 new Android tests with vectors signed by the Python module; 64 Android unit tests pass, JDK 17). NOT built into an APK with the new dependency, NOT run on a device, the key is NOT set in production, NOT live-probed.

## Plain-language control (2026-12-07)

`POST /api/v1/devices/{id}/nl-plan` (owner only, `app/phone_nl.py`): the owner types a request, Gemini (free tier
only, one call, 6 per minute and 150 per day) returns a plan, and the server checks every step against the
allowlist and payload rules. Safe steps are queued at once. Calls, messages, payments and installer or payment
apps wait as `pending_approval` for the confirm tap in the Phone Commands card. Kinds the phone cannot run yet
are rejected, not queued. The plan length is open (25-step safety bound). The plan and each step are written to
the audit log (`device.nl_plan`). The app declares `QUERY_ALL_PACKAGES` so `device.open_app` can launch any package.

## Telegram

Free text from the owner's linked Telegram chat goes through the same planner (`run_plan`, audit source `telegram`). Phone requests queue or wait for the confirm tap exactly as in the web box. Ordinary conversation (planner mode `chat`) falls through to the normal chat reply. Non-owner links never reach the planner. Rate limits are shared with the web route.

### Task tools in the Telegram chat (stage 2)

The planner can also answer with mode `action` (calls from the `apps/api/app/chat_actions.py` allowlist: task.list, task.get, task.create, task.retry, task.cancel, plan.preview) or mode `ask` (one clarifying question). Calls use the same task handlers and audit log (`chat.action`) as the web API. `task.cancel` waits for a plain yes in the chat; any other message drops it. The short conversation memory and the pending confirmation are in-process only and are lost on a restart.

### Site features in the Telegram chat (stage 3, first batch)

Tool `api` runs one operation from the fixed `API_OPS` catalog in `chat_actions.py` (contacts, memory, projects, monitors, notifications, quiet hours, language and theme, approvals, documents, knowledge search, budgets, skills, integrations, audit, SOC events, opportunities, templates, conversations, preferences, agents catalog) in-process as the owner with a 60-second token, so permissions, validation and audit match the web API. Deletes, monitor creation, approval decisions and skill runs wait for a plain yes. Anything outside the catalog (auth, admin, ops, device approvals, billing) is not reachable from chat.

Task edit and done (chat tools `task.update`, `task.complete`): `PATCH /api/v1/tasks/{id}` changes title, priority or note, and `POST /api/v1/tasks/{id}/complete` marks a task done. Both only work while the task has not started (pending, blocked, queued or awaiting approval, and no worker lock); running or finished tasks return 409. Both are audited (`task.updated`, `task.completed_by_owner`).

Personal to-dos: `task_type = "todo"` tasks are never claimed by the worker and never counted as stuck. The chat tool `task.create` makes a to-do by default (`run: true` makes a normal task A30 works on). To-dos stay `pending` until the owner edits or completes them.
Task delete: `DELETE /api/v1/tasks/{id}` removes a task that is not running (sub-tasks or history rows that point to it make it refuse with 409). Chat tool `task.delete` asks the owner to confirm first.

## Accessibility kinds (item 9)

Allowlisted and validated, always approval-required (prefix `device.ui_`), implemented on the phone through the accessibility service (opt-in) (see docs/adr/0003-accessibility-in-app-control.md):

| Kind | Payload |
|---|---|
| `device.ui_read` | `{}` |
| `device.ui_tap` | `{"text": str<=100}` |
| `device.ui_type` | `{"text": str<=500, "package": "com.x.y"}` |
| `device.ui_key` | `{"key": "back"|"home"|"recents"}` |
| `device.ui_scroll` | `{"direction": "up"|"down"}` |


## Chat catalog (program batch 1)

The chat gateway now covers 59 site operations (usage and forecast, task timeline/tree/comments, devices, dead letters, audit chain check, service status, whoami, conversation search and messages and more) plus three local tools: `time.now` (exact date, time, weekday), `math.calc` (arithmetic only, no code execution) and `date.diff`. A unit test checks every catalog operation against `openapi.yaml`.
