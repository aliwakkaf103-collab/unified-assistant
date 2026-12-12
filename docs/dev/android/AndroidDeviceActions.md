# AndroidDeviceActions

Developer page for the Kotlin class `AndroidDeviceActions` in `apps/android/app/src/main/java/com/a30/executive/phonecontrol/AndroidDeviceActions.kt` (163 lines at base `35575ad`). The file also holds `object PhoneControlChannels` (lines 25-33).

## Job

The real Android implementation of the `DeviceActions` interface (`SafeCommandExecutor.kt` lines 4-19). `SafeCommandExecutor` validates a command; this class performs it using system services. Constructor: `AndroidDeviceActions(context: Context)` (line 35).

## Public functions (all return false when the action cannot run)

| Function | What it does |
| --- | --- |
| `openApp(packageName)` (line 38) | gets the launch intent; returns false if the app is not installed. Posts a tap-to-open notification first (Android 10+ blocks background activity starts), then tries `startActivity`; a failed start falls back to the notification. |
| `showNotification(title, text)` (line 52) | posts on channel `phone_control`; false if notifications are disabled. |
| `setTorch(on)` (line 54) | picks the first camera with a flash unit and calls `setTorchMode`; false if none. |
| `vibrate(ms)` (line 65) | one-shot vibration; false if no vibrator. |
| `setClipboard(text)` (line 76) | sets a plain-text clip labelled "A30". |
| `openUrl(url)` (line 82) | re-checks `SafeCommandExecutor.isSafeHttpsUrl`, requires a resolvable activity, posts a tap-to-open notification and tries `startActivity`. |
| `ring(seconds)` (line 103) | "Find my phone": plays the default alarm sound (falls back to the default ringtone) at maximum alarm volume, then stops after `seconds` and restores the saved volume. |

### Ring details

State is guarded by `ringLock`. A second ring first calls `stopRingLocked`, which stops the tone, cancels the pending stop and restores the saved alarm volume, so the saved value is always the user's own (doc comment, lines 99-102; code lines 109-129, 133-140). The tone loops on API 28 and above (line 119).

`PhoneControlChannels.register(context)` (line 28) creates notification channel `phone_control` named "التحكم بالهاتف" with default importance, on API 26 and above. `PhoneControlService` and `postNotification` both call it.

## Who calls it

`PhoneControlService.onStartCommand` creates it with the application context and hands it to `SafeCommandExecutor` (`PhoneControlService.kt` line 50). Nothing else constructs it.

## Tests

No test covers this class: it depends on Android system services. The interface it implements is covered with fakes: `FakeActions` in `apps/android/app/src/test/java/com/a30/executive/phonecontrol/Fakes.kt` (line 28), used by `SafeCommandExecutorTest` and `CommandHandlersAllKindsTest`. The torch, vibration, ring and notification paths are unit-tested only through that fake, not tested on device.
