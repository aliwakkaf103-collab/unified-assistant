# DevicePoller

Source: `apps/android/app/src/main/java/com/a30/executive/phonecontrol/DevicePoller.kt`
(base commit `35575ad`, 89 lines). Package `com.a30.executive.phonecontrol`.

## Job

`DevicePoller` is the poll loop that lets the server drive the Android phone.
One round (`pollOnce`) fetches pending commands for the paired device, executes
each one locally, and posts an acknowledgement back for each command. `run`
repeats rounds until the poller is told to stop.

## Types in this file

- `PollerConfig` — `intervalMs` (default 15,000), `maxBackoffMs` (default
  300,000), `resultRetries` (default 3), `resultRetryDelayMs` (default 2,000).
  `effectiveIntervalMs` is `maxOf(intervalMs, MIN_INTERVAL_MS)` where
  `MIN_INTERVAL_MS` is 15,000, so the poll interval is never below 15 s,
  whatever was configured.
- `StopReason` — `NOT_PAIRED`, `UNAUTHORIZED`.
- `Step` — `Wait(delayMs)` (poll again after the delay) or `Stop(reason)`.
- `DevicePoller(api, store, executor, config, sleep)` — `api` is a
  `DeviceApiClient`, `store` a `DeviceTokenStore`, `executor` a
  `SafeCommandExecutor`, `sleep` an injectable suspend delay (production
  passes `delay`).

## Public functions

### `suspend fun pollOnce(): Step`

One poll + execute + ack round.

1. Reads the token from `store`. No token → `Step.Stop(NOT_PAIRED)`, with no
   network request.
2. Calls `api.pollCommands(token)`:
   - `PollOutcome.Unauthorized` → clears the stored token, `Step.Stop(UNAUTHORIZED)`.
   - `PollOutcome.Error` → `Step.Wait(backoff())` (see below).
   - `PollOutcome.Commands` → resets the failure counter, then for each
     command: skips ids already handled in this process (a `LinkedHashSet`
     capped at 500 entries, oldest evicted first), executes it via
     `executor.execute(cmd)`, and posts the ack with `sendResult`. If posting
     a result returns unauthorized, the token is cleared and the poller stops.
     After all commands, `Step.Wait(config.effectiveIntervalMs)`.
3. `sendResult` (private) retries a failed result post up to
   `config.resultRetries` times (default 3), sleeping
   `config.resultRetryDelayMs` (default 2 s) between attempts. Only an
   `Error` outcome is retried; any other outcome returns immediately.

### `suspend fun run(active: () -> Boolean): StopReason?`

Loops `pollOnce`, sleeping the returned wait delay between rounds, until a
round returns `Step.Stop` (returns that reason) or `active()` is false
(returns `null`, i.e. cancelled by the caller). `active` is checked before
every round.

### Backoff (private)

`backoff()` doubles the wait per consecutive failure
(`effectiveIntervalMs * 2^failures`, shift capped at 10) and caps it at
`max(maxBackoffMs, effectiveIntervalMs)`. A successful poll resets the
failure counter to 0.

## Who calls it

Only `PhoneControlService` (same package,
`PhoneControlService.kt`): `onStartCommand` builds a `DevicePoller` with the
default config, `DeviceApiClient(BuildConfig.API_BASE_URL, OkHttpTransport())`,
`EncryptedDeviceTokenStore`, `SafeCommandExecutor(AndroidDeviceActions(...))`
and `sleep = { delay(it) }`, then launches `poller.run { isActive }` in a
coroutine and calls `stopSelf()` when it returns (not paired, or token
rejected with 401). The service is a user-started/stopped foreground service;
`PhoneControlSection.kt` (same package) toggles it via
`PhoneControlService.start(context)` / `.stop(context)`.

## Tests

`apps/android/app/src/test/java/com/a30/executive/phonecontrol/DevicePollerTest.kt`
(10 tests, fakes in `Fakes.kt` in the same test package). Tests were read,
not run — no test result is claimed.

| Test | Covers |
| --- | --- |
| `interval_never_below_15s` | `effectiveIntervalMs` floor at 15 s, including via `pollOnce` |
| `executes_supported_refuses_rest_and_acks_each_with_command_id` | Execute + per-command ack; supported vs refused vs failed kinds |
| `same_command_id_never_executed_twice` | In-process dedupe by command id |
| `poll_401_clears_token_and_stops` | Poll 401 → token cleared, `Stop(UNAUTHORIZED)` |
| `result_401_clears_token_and_stops` | Result-post 401 → token cleared, stop |
| `not_paired_stops_without_any_request` | No token → `Stop(NOT_PAIRED)`, zero requests |
| `errors_back_off_exponentially_capped_and_reset_on_success` | 30 s → 60 s → capped 100 s → 15 s after success |
| `result_post_retries_then_gives_up_without_stopping` | 3 result attempts, 2 s sleeps, then waits normally |
| `result_gone_is_not_retried` | A 409 result is not retried |
| `run_loops_until_unauthorized` | `run` loops and returns the stop reason |
