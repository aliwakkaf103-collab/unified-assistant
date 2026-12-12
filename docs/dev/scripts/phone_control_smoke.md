# `scripts/phone_control_smoke.py`

Developer page for `scripts/phone_control_smoke.py` (95 lines), read at base commit `0ac4617a`. Emulated-device smoke test of phone control against a deployed API. It does what the Android app does and makes no model calls.

## What it does

`main()` (line 44) runs these steps and prints `PASS` or `FAIL` for each through `step()` (line 38):

1. Owner login: `POST /auth/session` (line 46).
2. Tenant slug from `GET /auth/me`, or `A30_TENANT_SLUG` (lines 50 to 54).
3. `POST /devices/enroll` (platform android, name `smoke-emulated`) expects 201 (line 55).
4. `POST /devices/{id}/pairing-code` expects 201, then `POST /devices/pair` expects 200 and a token starting `dvt.` (lines 60 to 65).
5. The same code again must return 400 (single use, line 66 to 67).
6. A device token on `GET /devices` must return 401 or 403 (lines 68 to 69).
7. `device.notify` is queued with status `queued`; `messages.send` comes back `pending_approval`; `shell.exec` is refused with 400 (lines 70 to 76).
8. The device polls `GET /device/commands` and must see only the queued safe command; posts a result; the owner sees `done` (lines 77 to 84).
9. In `finally`, the device is revoked and the revoked token must be refused (lines 85 to 89).

Exit 0 only when every step passed (line 91). The final line is `<passed>/<total> passed`.

## Inputs

`A30_EMAIL` and `A30_PASSWORD` are read directly with `os.environ[...]` (line 45), so a missing value raises `KeyError`. `A30_API` is the base including `/api/v1`; it defaults to a Render URL in code (line 16). `A30_TENANT_SLUG` is optional.

## Writes

On the target API it enrolls a device and queues commands, then revokes the device. The script does not delete the queued command rows. Whether revoking the device removes them was not checked.

## Who calls it

No workflow or test references it. Mentioned in `docs/ENV_VARS_REFERENCE.md` and `docs/dev/REPO_MAP.md`.

## Not verified

Not run. The default API host is a Render URL; the Render services are suspended per `docs/PROJECT_STATUS.md`, so set `A30_API` explicitly.
