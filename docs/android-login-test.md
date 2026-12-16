# Scripted Android login test (WebLoginTest)

Purpose: physical-device Firebase Test Lab runs (and local device runs) now cover a
LOGGED-IN screen, not just the login card. The test drives the real WebView UI with
espresso-web: waits for `#auth-email`, types email + password, submits the form, then
asserts the logged-in chrome renders (`[data-testid='user-menu']` and `#main-content`).
Each wait allows 150 s, and the test first pre-warms the web URL and the API
`/health` path (`API_BASE_URL + "/health"`), so a free-tier cold start does not
eat the login wait. That path is not a real API route — the live API answers 404
there (the real health routes are `/api/v1/health/live` and `/api/v1/health/ready`)
— but the hit still wakes the free-tier service, and the pre-warm is best-effort,
so the 404 is harmless.

## Credentials: secrets only, never committed

The test reads two instrumentation arguments:

- `a30Email` - a dedicated QA account email
- `a30Password` - its password

Use a dedicated QA account (same family as the qa27+ probe accounts). Do NOT use the owner's
account or any account with real data: the run creates a real login session. Without
both arguments the test self-skips (JUnit Assume), so secret-less CI stays green.
This automated run must use the QA account, never the owner's account — unlike
the manual owner-phone checklist in `docs/ANDROID_PHONE_TEST.md` (check 2), which
signs in with the owner account on the owner's own phone.

Store them as CI secrets, e.g. `A30_QA_EMAIL` / `A30_QA_PASSWORD`, and inject at run
time as shown below.

## Build (debug only)

espresso-web needs WebView debugging, which `WebHost.configure` enables only when
`BuildConfig.DEBUG` is true - so test the debug APK, not release.

    cd apps/android
    ./gradlew :app:assembleDebug :app:assembleDebugAndroidTest

The debug build already points at the live API (`A30_DEBUG_API_BASE_URL` default) and
the live web (`BuildConfig.WEB_URL`).

## Local device / emulator

    adb install app/build/outputs/apk/debug/app-debug.apk
    adb install app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
    adb shell am instrument -w \
      -e a30Email "$A30_QA_EMAIL" -e a30Password "$A30_QA_PASSWORD" \
      -e class com.a30.executive.WebLoginTest \
      com.a30.executive.test/androidx.test.runner.AndroidJUnitRunner

## Firebase Test Lab (physical devices)

    gcloud firebase test android run \
      --type instrumentation \
      --app app/build/outputs/apk/debug/app-debug.apk \
      --test app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk \
      --device model=medium_phone.arm,version=34,locale=en,orientation=portrait \
      --test-targets "class com.a30.executive.WebLoginTest" \
      --environment-variables a30Email="$A30_QA_EMAIL",a30Password="$A30_QA_PASSWORD" \
      --num-flaky-test-attempts=2 \
      --timeout 5m

`--num-flaky-test-attempts=2` re-runs a failed execution up to twice, absorbing
one-off device-farm hiccups (DNS, cold start overruns); a real login regression
still fails every attempt.

`--environment-variables` is mirrored to `am instrument -e` arguments, so the same two
keys work in both paths (verified against the gcloud reference, 2026-12-04).
Pick a device close to the owner's phone for the most representative run.

Heads-up: Firebase Test Lab is deprecated and shuts down 2027-09-30 (Google's
announcement; migration path is the Developer Device Platform). Fine to use now; the
test itself is runner-agnostic and works locally unchanged.

## What the run proves

- The WebView loads the live site on a real device/browser engine.
- Email+password login works end to end through the actual UI (not just the API).
- A logged-in screen renders: user menu + main content present.

Failure reading: timeout on `#auth-email` = site did not load (Render cold start or
WebView engine issue, check the Robo/video artifacts); timeout on `user-menu` =
login itself failed (wrong credentials, lockdown mode, or a login regression).

Not done here: the instrumented test was written but not executed (no Android SDK /
device in the builder sandbox); first run belongs to the lead's CI or a local machine
with the SDK.
