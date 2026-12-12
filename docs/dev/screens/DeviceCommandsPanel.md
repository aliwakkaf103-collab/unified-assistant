# DeviceCommandsPanel — developer page

Source: `apps/web/src/screens/DeviceCommandsPanel.tsx`
(283 lines, read at base `64bee44`).
Helpers: `apps/web/src/screens/deviceCommandPayload.ts`
(`PAYLOAD_FIELDS`, `payloadFieldsFor`, `buildPayload`).
Tests: `apps/web/src/screens/deviceCommandsPanel.test.tsx` (106 lines, vitest).
Translations: `apps/web/src/i18n/translations.ts` (ar + en).

## What it is

`DeviceCommandsPanel` is the phone-control command panel (phone control ops
13/14, per the file header comment): it queues allowlisted commands to an
enrolled device and decides approvals for commands that need one. Anything
touching messages, calls, or payments stays in `pending_approval` until
someone with `approval:decide` approves it here.

Exports:

- `DeviceCommandsPanel({ refreshKey, soon })` — the panel itself, rendered
  inside a `Card` titled with `deviceCommandsTitle`.
- `DeviceCommandList({ commands, lang, onDecide, soon })` — the command
  history table.
- `COMMAND_STATUS_KEYS` — status value → translation key map.
- `selectableDevices(rows)` — filters out devices whose `status` is
  `revoked`; revoked devices are never offered in the device picker.
- `pickDeviceId(cur, rows)` — keeps the current pick while it is still
  selectable, otherwise falls back to the first selectable device (or `""`).
- `commandStatusLabel(t, status)` — localized label for a status, or the raw
  status string when unknown.
- `deviceSetKey(rows)` — a `"<id>:<status>|…"` string that changes whenever
  the enrolled/revoked device set changes, so the panel can re-read
  `/devices` on its own.

## What the screen shows

- A **Refresh** link-button (`refresh` key) in the card actions, next to a
  `SoonTag` when the `soon` prop is set. All form controls and the refresh
  button are disabled while `soon` is true.
- A **queue form**: a device picker (option text is `device_name`), a
  command-kind picker (option text is the raw kind string, `dir="ltr"`), one
  input per payload field of the selected kind (see "Payload fields" below),
  a **Queue** submit button (`deviceCommandQueue`), and a warning badge
  (`deviceCommandNeedsApproval`) when the selected kind requires approval.
- A **command table** (`DeviceCommandList`) with five columns:
  `deviceCommandColCommand`, `deviceCommandColStatus`,
  `deviceCommandColResult`, `deviceCommandColTime`,
  `deviceCommandColActions`. Each row shows the kind, a status `Badge`
  (tone from `STATUS_TONES`), the result (stringified JSON when the result
  is an object), and the time (`formatDateTime` of `completed_at` ??
  `delivered_at` ?? `created_at`). When the table is empty it shows
  `deviceCommandEmpty`.
- For rows in `pending_approval`, **Approve** / **Reject** mini-buttons
  (`approve` / `reject`, aria-labelled `"<Approve|Reject>: <kind>"`). Clicking
  one opens a `ConfirmDialog` (`deviceCommandApproveTitle` /
  `deviceCommandRejectTitle`, `deviceCommandApproveMsg` /
  `deviceCommandRejectMsg`, `confirm` / `cancel`); confirming sends the
  decision. Approve/reject buttons are disabled while `soon` is true.
- Feedback: an error `StateBanner` on failure, an info `StateBanner` notice
  after queueing (`deviceCommandAwaitingApproval` when the new command is
  `pending_approval`, otherwise `deviceCommandQueued`). When the initial
  read returns 403, the form and table are hidden and
  `deviceCommandNoPermission` is shown instead.

## API calls

All calls go through `apiFetch` from `../api/client`; errors are shown via
`friendlyError`. Base paths are relative to the API root configured in the
web app (not verified here — see "Not verified").

| Call | When |
| --- | --- |
| `GET /devices` | On mount, and on manual refresh / `refreshKey` change. |
| `GET /device-commands/allowlist` | On mount (with `/devices`, in one `Promise.all`). |
| `GET /devices/{deviceId}/commands` | Whenever the selected device changes, after queueing, after a decision, and on manual refresh. |
| `POST /devices/{deviceId}/commands` with body `{ kind, payload }` | On form submit, via `guardedSubmit("device-cmd:queue", …)`. |
| `POST /device-commands/{id}/decision` with body `{ decision, reason: decision }` | On confirming an approve/reject decision, where `decision` is `"approved"` or `"rejected"`. Note: `reason` is set to the decision value itself. |

Behaviour notes:

- The device list is re-read whenever the `refreshKey` prop changes
  (skipping the first render), so enrolling or revoking a device elsewhere
  on the screen refreshes this list without a manual refresh.
- On a 403 from the initial `/devices` + allowlist read, `readForbidden` is
  set and the panel shows the no-permission message; other errors set the
  error banner.
- A failed `GET /devices/{id}/commands` clears the command list and shows
  the error banner.
- Submit is a no-op when no device or no kind is selected. Invalid payloads
  are rejected client-side first (see below) and show
  `cmdPayloadInvalid` with the offending field's label substituted for
  `{field}`.

## Payload fields

`payloadFieldsFor(kind)` (from `deviceCommandPayload.ts`) returns the fields
for the selected kind; `buildPayload(kind, values)` validates and converts
them, mirroring the API's `validate_command_payload`
(`apps/api/app/device_command_policy.py` — not read here). The seven kinds
in `PAYLOAD_FIELDS`:

| Kind | Fields (name — label key — type — required — limits) |
| --- | --- |
| `device.open_app` | `package` — `cmdPayloadPackage` — text — required — max 150, ltr |
| `device.notify` | `text` — `cmdPayloadText` — text — required — max 300; `title` — `cmdPayloadTitle` — text — optional — max 80 |
| `device.torch` | `on` — `cmdPayloadOn` — bool — required (rendered as a select: `cmdPayloadTorchOn` / `cmdPayloadTorchOff`) |
| `device.vibrate` | `ms` — `cmdPayloadMs` — int — required — min 1, max 2000, ltr |
| `device.clipboard_set` | `text` — `cmdPayloadText` — text — required — max 300 |
| `device.open_url` | `url` — `cmdPayloadUrl` — url — required — max 2000, ltr |
| `device.ring` | `seconds` — `cmdPayloadSeconds` — int — optional — min 1, max 20, ltr |

`buildPayload` rejects: empty required fields, `bool` values other than
`"true"`/`"false"`, non-integer or out-of-range `int` values, over-long
text, and `url` values that do not start with `https://`. Unknown kinds
(`payloadFieldsFor` returns `[]`) build an empty payload successfully.

## Command statuses

`COMMAND_STATUS_KEYS` maps the seven known statuses to translation keys,
with badge tones in `STATUS_TONES`:

| Status | Key | Tone |
| --- | --- | --- |
| `pending_approval` | `cmdStatusPendingApproval` | warning |
| `queued` | `cmdStatusQueued` | neutral |
| `delivered` | `cmdStatusDelivered` | warning |
| `done` | `cmdStatusDone` | success |
| `failed` | `cmdStatusFailed` | danger |
| `expired` | `cmdStatusExpired` | danger |
| `rejected` | `cmdStatusRejected` | danger |

An unknown status renders its raw string with a neutral tone.

## Translation keys

All keys used by this screen were checked against
`apps/web/src/i18n/translations.ts` at base `64bee44`: each of the 40 keys
below is present once in the `ar` block and once in the `en` block
(`grep -c "^ *<key>:"` returned 2 for every key). Example values:
`deviceCommandsTitle` — ar "أوامر الهاتف", en "Phone Commands";
`cmdStatusPendingApproval` — ar "بانتظار الموافقة", en "Awaiting approval".

- Panel/form: `deviceCommandsTitle`, `refresh`, `deviceCommandDevice`,
  `deviceCommandLabel`, `deviceCommandQueue`, `deviceCommandNeedsApproval`,
  `deviceCommandNoPermission`, `deviceCommandAwaitingApproval`,
  `deviceCommandQueued`, `cmdPayloadInvalid`.
- Table: `deviceCommandEmpty`, `deviceCommandColCommand`,
  `deviceCommandColStatus`, `deviceCommandColResult`,
  `deviceCommandColTime`, `deviceCommandColActions`.
- Statuses: `cmdStatusPendingApproval`, `cmdStatusQueued`,
  `cmdStatusDelivered`, `cmdStatusDone`, `cmdStatusFailed`,
  `cmdStatusExpired`, `cmdStatusRejected`.
- Decisions: `approve`, `reject`, `deviceCommandApproveTitle`,
  `deviceCommandRejectTitle`, `deviceCommandApproveMsg`,
  `deviceCommandRejectMsg`, `confirm`, `cancel`.
- Payload fields: `cmdPayloadPackage`, `cmdPayloadText`, `cmdPayloadTitle`,
  `cmdPayloadOn`, `cmdPayloadMs`, `cmdPayloadUrl`, `cmdPayloadSeconds`,
  `cmdPayloadTorchOn`, `cmdPayloadTorchOff`.

## Tests

`apps/web/src/screens/deviceCommandsPanel.test.tsx` (vitest, 106 lines).
It renders `DeviceCommandList` to static markup inside `I18nProvider` and
tests the exported helpers directly. It does **not** render the full
`DeviceCommandsPanel` and does **not** test any API call.

- `DeviceCommandList`: every known status has an ar and en label; approve /
  reject buttons appear (named by command kind) only for
  `pending_approval` rows; localized status labels and the empty state
  render.
- Device picker: `selectableDevices` filters out revoked devices;
  `pickDeviceId` keeps a still-valid selection and replaces a revoked or
  missing one (including the empty-list case).
- Device list auto refresh: `deviceSetKey` changes when a device is enrolled
  or revoked, and stays the same otherwise.
- Payload per executed kind: all seven kinds in `PAYLOAD_FIELDS` build a
  valid payload from example values (including `device.ring` with no fields
  and `device.ping`, an unknown kind, building `{}`); invalid values are
  rejected (vibrate `2001` / `1.5`, non-`https` or `javascript:` URLs,
  missing torch `on`, blank notify text, ring `21` seconds); every payload
  field label exists in ar and en.

Test run status: not verified — the tests were read, not run (see below).

## Not verified

- The test suite was **not run**; nothing here claims the tests pass.
- Which route or parent screen mounts `DeviceCommandsPanel`, and what
  `refreshKey` / `soon` values it receives: not found in
  `apps/web/src/screens/CoreScreens.tsx`, `apps/web/src/App.tsx`,
  `apps/web/src/main.tsx`, or `apps/web/src/screens/ConversationsScreen.tsx`
  (none of them reference `DeviceCommandsPanel` at base `64bee44`).
- The API base URL the web app uses and the server-side behaviour of the
  five endpoints (including whether `approval:decide` is enforced
  server-side): not read — only the client calls in this file were checked.
- `apps/api/app/device_command_policy.py` (`validate_command_payload`),
  cited in `deviceCommandPayload.ts` as the mirror of the client limits:
  not read, so the claim that client and server limits match is the
  file's own comment, not verified here.
- Live behaviour (queueing a real command, approval flow end-to-end):
  not tested.

## Quick buttons (2026-12-07)

`DeviceCommandsPanel` shows one-tap buttons above the form, defined in `screens/quickPhoneActions.ts`:
flashlight on/off, ring 5 s, vibrate, notify, clipboard (uses the text box), open WhatsApp
(`device.open_app` with `com.whatsapp`) and open the A30 site (`device.open_url`). Each posts to
`/devices/{id}/commands` and refreshes the list after 12 s and 24 s. Tests: `deviceCommandsPanel.test.tsx`.
