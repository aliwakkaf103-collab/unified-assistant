# Device pairing (`device_pairing.py`)

Op 12: one-time pairing code, commands-only device token, revoke. The
module docstring states the flow: an authenticated user enrolls a device
(existing endpoint), asks for a pairing code, and the phone exchanges the
code — once, within a short TTL — for a device token. The token only
authenticates the two `/api/v1/device/commands` routes and is rejected
everywhere else; revoking the device kills its token. Only SHA-256 hashes
of codes and tokens are stored.

Source: `apps/api/app/device_pairing.py`. All function names below are
from the code at batch base commit `9f75c92`; the file is byte-identical
at current main `8e3e5e4` (verified 2026-12-05), so the claims hold at
both commits.

Platform root in the repo:
`01_Projects/A30_AI_Executive/Implementation/AI-Platform/`

## What the module does

- `create_pairing_code` — mints an 8-character code (`_new_code`,
  alphabet `CODE_ALPHABET`, no `0`/`O`/`1`/`I`, returned as `XXXX-XXXX`)
  with a 600-second TTL (`CODE_TTL_SECONDS`). It first voids any unused
  older code for the device, then stores only the hash
  (`hash_token(_normalize_code(code))`). A revoked device gets 409.
- `pair_device` — exchanges a code for a device token. It looks the
  tenant up by slug, finds the code by its hash, and only the request
  that atomically flips `used_at` from NULL wins, so a code is
  single-use. The token is `dvt.<tenant-uuid>.<secret>`
  (`TOKEN_PREFIX`, `TOKEN_SCOPE = "commands"`) and only its hash is
  stored. `pair_device` is the one route here with no user login; it is
  rate-limited to 10 attempts per client IP
  (`auth_rate_limiter.allow(f"devpair:{client_ip}")`) and returns
  `INVALID_PAIRING_CODE` (400) for a wrong, expired, used, or
  cross-tenant code.
- `revoke_device` — marks the device `revoked`, revokes all its live
  tokens, voids its unused codes, and fails its queued/delivered
  commands with `{"error": "device_revoked"}`.
- `pairing_status` — per-device pairing state: count of active
  (non-revoked) tokens and last use, from `device_tokens`.
- `queue_command` — queues a command for a paired device. The kind must
  be on the allowlist (`COMMAND_ALLOWLIST`); the payload is validated
  (`validate_command_payload`) and capped at 4 KB; kinds needing
  approval start as `pending_approval` (`command_requires_approval`),
  others as `queued`. At most `MAX_PENDING_COMMANDS` (50) pending per
  device. The allowlist, validation, and approval rules themselves live
  in `app/device_command_policy.py` (ops 13/14), not here.
- `list_device_commands` — lists a device's commands (latest 50) after
  sweeping expired ones (`expire_due_commands`); rows are normalised by
  `_cmd_row`, which parses the stored JSON `payload`/`result`.
- `device_poll_commands` — the device (token only) polls its `queued`
  commands (oldest first, max 20) and each returned command flips to
  `delivered`. `pending_approval` commands are never selected.
- `device_command_result` — the device (token only) reports `done` or
  `failed` for a `delivered` command; a result for an `expired` command
  gets 409, anything else not awaiting a result gets 404. Results are
  capped at 4 KB.
- `get_device_context` — the auth dependency for the two device routes.
  It accepts only `Bearer dvt.<tenant-uuid>.<secret>`; user JWTs are
  refused. It looks the token up by hash, rejects revoked tokens,
  revoked devices, and any scope other than `commands`, and updates
  `last_used_at` / `last_seen_at` on success.
- `_get_device` — shared helper: validates the `device_id` is a UUID
  and loads the device row for the tenant, else 404.
- `_normalize_code` — upper-cases a code and strips non-alphanumerics,
  so a lowercase, dash-less code works the same way.

## Routes / entry points

All routes live on the module-level `router` (`APIRouter()`), tag
`Devices` except the two device-token routes, which are tagged `Device`.

| Route | Function | Auth |
|---|---|---|
| `POST /api/v1/devices/{device_id}/pairing-code` (201) | `create_pairing_code` | user, `device:write` |
| `POST /api/v1/devices/pair` | `pair_device` | none; IP rate limit (10) |
| `POST /api/v1/devices/{device_id}/revoke` | `revoke_device` | user, `device:write` |
| `GET /api/v1/devices/pairing-status` | `pairing_status` | user, `device:read` |
| `POST /api/v1/devices/{device_id}/commands` (201) | `queue_command` | user, `device:write` |
| `GET /api/v1/devices/{device_id}/commands` | `list_device_commands` | user, `device:read` |
| `GET /api/v1/device/commands` | `device_poll_commands` | device token (`get_device_context`) |
| `POST /api/v1/device/commands/{command_id}/result` | `device_command_result` | device token (`get_device_context`) |

User auth goes through `require_perm` (`app/deps.py`); responses use
`ok_response` (`app/envelope.py`); errors are `ApiError`
(`app/deps.py`). Request bodies are `PairRequest`,
`CommandCreateRequest`, and `CommandResultRequest` (Pydantic models in
this module).

## What calls it

- `apps/api/app/main.py` mounts it: `from app.device_pairing import
  router as device_pairing_router` and
  `app.router.routes.extend(device_pairing_router.routes)`. Nothing else
  in the API imports this module; the routes are reached only over
  HTTP. `get_device_context` is used only by `device_poll_commands`
  and `device_command_result` inside this module.
- The device must already exist before any route here is useful:
  enrollment is `enroll_device` in `main.py`
  (`POST /api/v1/devices/enroll`, 201).
- The paired device (phone) calls `pair_device` once, then
  `device_poll_commands` and `device_command_result` with the token.
  The web UI / user calls the `device:write` and `device:read` routes.

## What it reads and writes

Database access is through `db_session` (`app/db.py`), tenant-scoped
except for the slug lookup in `pair_device`, which opens an unscoped
session first.

Reads:

- `create_pairing_code` — `devices` (`_get_device`: id, status),
  `tenants` (slug).
- `pair_device` — `tenants` (id by slug, `status = 'active'`),
  `device_pairing_codes` (by code hash), `devices` (status).
- `revoke_device`, `queue_command`, `list_device_commands` —
  `devices` via `_get_device`; `queue_command` also counts pending
  rows in `device_commands`.
- `pairing_status` — `device_tokens` grouped by device.
- `get_device_context` — `device_tokens` joined to `devices` by
  token hash.
- `device_poll_commands`, `device_command_result` — `device_commands`
  (and `expire_due_commands` from `device_command_policy`).

Writes:

- `create_pairing_code` — voids unused codes and inserts one row in
  `device_pairing_codes` (hash only); audit event
  `device.pairing_code_created` (`record_audit_event`, `app/helpers.py`).
- `pair_device` — marks the code used, inserts one row in
  `device_tokens` (hash only, scope `commands`), touches
  `devices.last_seen_at`; audit event `device.paired`.
- `revoke_device` — `devices.status = 'revoked'`, revokes rows in
  `device_tokens`, voids unused codes, fails open commands; audit
  event `device.revoked` (with `tokens_revoked` count).
- `queue_command` — inserts one row in `device_commands`; audit event
  `device.command_queued`.
- `device_poll_commands` — flips polled commands to `delivered`;
  `device_command_result` — sets status/result/completed time.
- `get_device_context` — updates `device_tokens.last_used_at` and
  `devices.last_seen_at` on every successful authentication.

Secrets: codes and tokens are generated with `secrets`
(`_new_code`, `pair_device`) and stored only as SHA-256 hex digests
(`hash_token` in `app/security.py`:
`hashlib.sha256(raw.encode("utf-8")).hexdigest()`). No plaintext code
or token is ever written to the database.

## Tests

`tests/unit/test_device_pairing_op12.py` (`TestDevicePairing`,
SQLite via `init_db`, `TestClient(app)`) covers this module end to
end over HTTP:

- `test_full_flow_code_is_one_time` — `create_pairing_code` +
  `pair_device` full flow, token starts `dvt.`, scope `commands`,
  reusing a code fails with `INVALID_PAIRING_CODE`, lowercase/dash-less
  code works.
- `test_new_code_replaces_old_and_wrong_tenant_fails` — a second code
  voids the first; a code fails for the wrong tenant and unknown slug.
- `test_expired_code_rejected` — an expired code is rejected.
- `test_code_and_token_stored_hashed_only` — neither the plaintext code
  nor token appears in `device_pairing_codes` / `device_tokens`.
- `test_token_is_commands_only` — the device token works on
  `device_poll_commands` and is refused (401) on user routes; a user
  JWT is refused on the device route.
- `test_command_round_trip_and_isolation` — `queue_command` → poll →
  result → `list_device_commands`; cross-tenant isolation for queueing
  and polling.
- `test_revoke_kills_token_and_blocks_repair` — `revoke_device`
  revokes 1 token, the token then gets 401, new codes/commands get 409,
  `pairing_status` drops the device, and a `device.revoked` audit event
  is recorded.
- `test_pair_is_rate_limited` — 10 bad pairing attempts return 400,
  the 11th returns 429.
- `test_pairing_requires_auth_and_valid_device` — code creation needs
  auth, rejects a non-UUID device id (404) and another tenant's device
  (404).

Related but not covering this module: `tests/unit/
test_device_command_policy_op13_14.py` covers the imported policy
helpers (`COMMAND_ALLOWLIST`, `validate_command_payload`,
`command_requires_approval`, `expire_due_commands`) from
`app/device_command_policy.py`. No other test file names this module:
`test_device_field_bounds.py`, `test_device_id_uuid.py`,
`test_devices_enroll_authz_isolation_b6.py`, `test_devices_limit.py`,
and `test_devices_list_shape.py` were checked and do not import or
reference `device_pairing`. The tests were not run for this page; the
claims above are from reading the module and the test file, not from a
test run.
