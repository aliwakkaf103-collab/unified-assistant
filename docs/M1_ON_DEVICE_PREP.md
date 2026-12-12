# M1 on-device: APK, test plan, pairing steps (prepared 2026-12-06)

Nothing here is tested on a real phone. Status: prepared, NOT run on a device.

## APK

- Built by CI: workflow "A30 Android build" (`.github/workflows/a30-android-apk.yml`), last successful run on main at commit 23916845 (Google sign-in from the app), run id 47637333941, artifact `A30-debug-apk` (kept 14 days). A manual run is possible with "Run workflow" if the artifact has expired.
- Local build also works: JDK 17, Android SDK 35, Gradle 8.9, `gradle --offline assembleDebug` (the local APK in the sandbox is older than the CI one, do not use it).
- Unit tests: 67 JVM tests pass (`testDebugUnitTest`). No emulator or device run of the new code.

## Install

Follow `docs/ANDROID_PHONE_TEST.md` sections 1 and 2 (download, install from the browser or file manager only, switch unknown sources off after).

## Pairing steps (phone control)

1. Web app: enroll the device, then create a pairing code (`POST /api/v1/devices/{id}/pairing-code`). The code lives 10 minutes and works once.
2. App: enter the tenant slug and the code. The app calls `POST /api/v1/devices/pair` and stores the device token in encrypted storage.
3. Optional: set `A30_DEVICE_SIGNING_KEY` on the server before pairing so the phone pins the signing key (`docs/android-phone-control.md`). Not set in production today.
4. Revoke from the web app at any time; the token stops working at once.

## Test plan

Run `docs/ANDROID_PHONE_TEST.md` in this order and record each result there:

1. Section 3, checks 1 to 6 (open, login, RTL, send a message, offline banner, session persistence). Check 2 can also use Google sign-in now (M2) if the Google button is shown.
2. Section 3, checks 7 to 15 (notifications, quiet hours, forecast card, header menu, drawer, top bar). Check 12 changed: monitors are ON in production since 2026-12-06, so a site-down notice is possible; the preference toggles still apply.
3. Section 4, the phone-control checklist (pairing, a harmless command, approval, revoke).
4. Voice (M4): tap Listen on a reply and speak into the mic once; both are NOT tested on a phone yet.
5. Telegram (M9): see `docs/TELEGRAM_M9.md`, separate from the phone.

## Gate

An item counts as passed only when seen on the real phone. Until then every report says "NOT tested on a device".
