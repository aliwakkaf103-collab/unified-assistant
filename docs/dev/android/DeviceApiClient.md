# DeviceApiClient

Developer page for the Kotlin class `DeviceApiClient` in `apps/android/app/src/main/java/com/a30/executive/phonecontrol/DeviceApiClient.kt` (107 lines at base `35575ad`).

## Job

It is the phone's HTTP client for the three device-pairing endpoints served by `apps/api/app/device_pairing.py` (named in the file header comment, lines 8-14). It does no I/O itself: every call goes through an injected `HttpTransport`, and it turns raw responses into small sealed result types so callers never see HTTP details.

Constructor: `DeviceApiClient(baseUrl: String, transport: HttpTransport)` (line 15). A missing trailing slash on `baseUrl` is added (line 16).

## Public functions

| Function | Request | Result type |
| --- | --- | --- |
| `pair(tenantSlug, code)` (line 19) | `POST devices/pair`, JSON body `{tenant_slug, code}`, both trimmed, no auth header | `PairOutcome` |
| `pollCommands(deviceToken)` (line 38) | `GET device/commands`, `Authorization: Bearer <token>` | `PollOutcome` |
| `postResult(deviceToken, commandId, ack)` (line 67) | `POST device/commands/{id}/result`, body `{status, result}` | `ResultOutcome` |

The result types live in `apps/android/app/src/main/java/com/a30/executive/phonecontrol/Models.kt` (lines 37-57).

### How responses are mapped

- `pair`: IOException gives `NetworkError`; 429 gives `RateLimited`; any other non-200 gives `Rejected(code, errorCode)` where `errorCode` is read from `error.code` in the body; a 200 is accepted only when `data.device_token` starts with `dvt.` and `data.device_id` is present, otherwise `Rejected(code, null)` (lines 29-35).
- `pollCommands`: IOException or any status other than 200/401 gives `Error`; 401 gives `Unauthorized`; a 200 body must carry `data.items` as an array, else `Error`. Items without a string `id` or `kind` are skipped. A `payload` that is not a JSON object becomes an empty map (lines 44-64).
- `postResult`: 200 gives `Ok`; 401 gives `Unauthorized`; 404 and 409 give `Gone` (command expired or not awaiting a result, retry will not help); anything else, or IOException, gives `Error` (lines 79-84).

### Token handling

The device token is only ever placed in the `Authorization` header (`jsonHeaders`, lines 87-91). It is never put in a URL or body. `PairedDevice.toString()` prints `<redacted>` (Models.kt line 34).

## Who calls it

- `PhoneControlService.onStartCommand` builds one for the poll loop, with `OkHttpTransport()` (`apps/android/app/src/main/java/com/a30/executive/phonecontrol/PhoneControlService.kt` line 48).
- `PhoneControlSection` builds one for the pairing UI (`apps/android/app/src/main/java/com/a30/executive/phonecontrol/PhoneControlSection.kt` line 50).
- `DevicePoller` takes it as constructor parameter `api` and calls `pollCommands` and `postResult` (`apps/android/app/src/main/java/com/a30/executive/phonecontrol/DevicePoller.kt` line 23).

## Tests

- `apps/android/app/src/test/java/com/a30/executive/phonecontrol/DeviceApiClientTest.kt`: pair success (path, body, redacted token), pair failure modes, base URL without a trailing slash, poll parsing and bearer header, poll statuses, post-result path, body and statuses.
- `apps/android/app/src/test/java/com/a30/executive/phonecontrol/DeviceTokenHandlingTest.kt`: the token appears only in the header, never in URL or body (line 9).
- `apps/android/app/src/test/java/com/a30/executive/phonecontrol/DevicePollerTest.kt` uses it through `DevicePoller` with a fake transport.

Fake transport: `FakeTransport` in `apps/android/app/src/test/java/com/a30/executive/phonecontrol/Fakes.kt`.
