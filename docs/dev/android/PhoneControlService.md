# PhoneControlService

Developer page for the Kotlin class `PhoneControlService` in `apps/android/app/src/main/java/com/a30/executive/phonecontrol/PhoneControlService.kt` (81 lines at base `35575ad`).

## Job

A foreground `Service` that runs the command poll loop while the user has phone control switched on. Doc comment (line 21): visible notification with a stop action, started and stopped only by the user.

## Public functions

- `onStartCommand(intent, flags, startId)` (line 26):
  - If the intent action is `ACTION_STOP` (`com.a30.executive.phonecontrol.STOP`), it calls `stopSelf()` and returns `START_NOT_STICKY` (lines 27-30).
  - Otherwise it registers the notification channel, builds an ongoing notification titled "A30" with text "التحكم بالهاتف مفعّل" and an action button "إيقاف" that sends the stop intent (lines 31-40), and calls `startForeground` with type `DATA_SYNC` on API 29 and above (lines 41-45).
  - If no job is active it creates a `DevicePoller` from `DeviceApiClient(BuildConfig.API_BASE_URL, OkHttpTransport())`, `EncryptedDeviceTokenStore(this)` and `SafeCommandExecutor(AndroidDeviceActions(applicationContext))`, and launches `poller.run { isActive }` on an IO scope; when `run` returns (not paired, or the token was rejected with 401) it calls `stopSelf()` (lines 46-57).
  - Returns `START_NOT_STICKY`: the system does not restart it after a kill.
- `onDestroy()` cancels the coroutine scope (line 61).
- `onBind` returns null: not a bound service (line 66).
- Companion `start(context)` uses `startForegroundService` on API 26 and above (line 72). Companion `stop(context)` calls `stopService` (line 77).

## Declaration

`AndroidManifest.xml` lines 40-43 declare it with `exported="false"` and `foregroundServiceType="dataSync"`. Permissions `FOREGROUND_SERVICE` and `FOREGROUND_SERVICE_DATA_SYNC` are declared on lines 11-12.

## Who calls it

`PhoneControlSection` calls `PhoneControlService.start` and `PhoneControlService.stop` from its Start/Stop toggle (line 70) and from the button that also clears the stored token and the paired state (line 73) (`PhoneControlSection.kt`).

## Tests

No unit test covers this class directly: it needs Android framework classes. Its parts are covered separately: `DevicePollerTest` for the loop, `SafeCommandExecutorTest` for the executor, `DeviceApiClientTest` for the client. Status wording for the feature as a whole: unit-tested, not tested on device.
