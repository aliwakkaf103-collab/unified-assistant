# SafeCommandExecutor

Developer page for the Kotlin class `SafeCommandExecutor` in `apps/android/app/src/main/java/com/a30/executive/phonecontrol/SafeCommandExecutor.kt` (121 lines at base `35575ad`). The same file declares the interface `DeviceActions` (lines 4-19).

## Job

It is the allow-list between a command the server queued and anything the phone does. `DeviceKinds.SUPPORTED` (`Models.kt` line 12) holds exactly seven kinds. Anything else is not executed, only acknowledged as failed with `refused:not_supported_on_device` (lines 24-27). Validation of each payload happens here, before `DeviceActions` is called.

Constructor: `SafeCommandExecutor(actions: DeviceActions)` (line 21).

## Public functions

`execute(cmd: DeviceCommand): CommandAck` (line 23). It dispatches on `cmd.kind` and wraps the handler in a try/catch: an exception becomes `failed("execution_failed", {type: <exception class name>})`, so the exception message is never sent back (lines 39-41).

Companion object (line 99): constants `MAX_VIBRATE_MS = 2000`, `MAX_URL = 2000`, `MAX_RING_SECONDS = 20`, `DEFAULT_RING_SECONDS = 20`, `MAX_TITLE = 80`, `MAX_TEXT = 300`, `PACKAGE_RE`, and the function `isSafeHttpsUrl(url)` (line 106).

### Per-kind rules

| Kind | Valid payload | Failure codes |
| --- | --- | --- |
| `device.open_app` | `package` matching `PACKAGE_RE`, at most 150 chars | `invalid_payload`, `app_not_found` |
| `device.notify` | `text` 1-300 chars, optional `title` up to 80 (default "A30") | `invalid_payload`, `notifications_disabled` |
| `device.torch` | `on` must be a boolean | `invalid_payload`, `no_flash_unit` |
| `device.vibrate` | `ms` whole number 1-2000 | `invalid_payload`, `no_vibrator` |
| `device.clipboard_set` | `text` not blank, at most 300 chars; ack carries only `length`, never the text | `invalid_payload`, `clipboard_unavailable` |
| `device.open_url` | `url` passing `isSafeHttpsUrl` | `invalid_payload`, `no_app_for_url` |
| `device.ring` | optional `seconds` whole number 1-20, default 20 | `invalid_payload`, `cannot_ring` |

`wholeNumber` (line 67) accepts Int, Long and Double values that are whole and in Int range, and rejects booleans and strings.

`isSafeHttpsUrl` accepts only absolute `https://` URLs, up to 2000 chars, with no whitespace or control characters, a non-empty host of letters, digits, dots and hyphens, and no `@` (credentials) in the authority. `javascript:`, `intent:`, `file:` and `http:` are refused (lines 105-115).

## Who calls it

- `PhoneControlService.onStartCommand` wraps `AndroidDeviceActions` in it (`PhoneControlService.kt` line 50).
- `DevicePoller` holds it as `executor` (`DevicePoller.kt` line 25).
- `AndroidDeviceActions.openUrl` re-checks the URL with `SafeCommandExecutor.isSafeHttpsUrl` (`AndroidDeviceActions.kt` line 83).

## Tests

- `apps/android/app/src/test/java/com/a30/executive/phonecontrol/SafeCommandExecutorTest.kt`: refused kinds never reach the actions, each handler's valid and invalid payloads, exception containment (line 76), vibrate range, clipboard never echoed, https-only URLs, ring cap and default.
- `apps/android/app/src/test/java/com/a30/executive/phonecontrol/CommandHandlersAllKindsTest.kt`: every kind through `execute`, plus `isSafeHttpsUrl` edge cases (lines 186-191).
- Note: the test `supported_set_is_exactly_three` (line 13) is misnamed. It asserts all seven kinds.
