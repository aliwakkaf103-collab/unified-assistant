# WebHost

Developer page for the Kotlin `object WebHost` in `apps/android/app/src/main/java/com/a30/executive/WebHost.kt` (182 lines at base `35575ad`). The file also declares the `WebHostCallbacks` interface (lines 31-38) and the `DownloadBridge` class (lines 41-86).

## Job

The Android app is a WebView on the live web app. `WebHost` configures that WebView in one place so `MainActivity` stays small: JavaScript settings, cookie policy, the download bridge, and the Chrome and WebView clients that report progress, errors and external links.

## Public members

- `WebHost.BRIDGE = "A30Android"` (line 89): the JavaScript interface name page code calls.
- `blobScript(blobUrl, mime, name): String` (line 92): returns JS that fetches a `blob:` URL inside the page, reads it as a data URL and calls `A30Android.save(name, mime, base64)`. Backslashes and single quotes in the inputs are escaped.
- `configure(web, cb, bridge)` (line 102): applies settings and installs clients.

### What `configure` sets

- `setWebContentsDebuggingEnabled(BuildConfig.DEBUG)` only (line 105).
- JavaScript, DOM storage and database on; file access and content access off; mixed content never allowed; zoom off (lines 107-114).
- User agent gets the suffix ` A30AndroidApp/<VERSION_NAME>` (line 115).
- Cookies accepted, including third-party cookies for this WebView (lines 116-118).
- Download listener forwards to `cb.download` (line 120).
- `shouldOverrideUrlLoading`: URLs for which `WebPolicy.isInApp` is true stay in the WebView, all others go to `cb.openExternal` (lines 140-145).
- SSL errors cancel the load (line 158). `onPageFinished` flushes cookies (line 163).
- Main-frame load errors, and HTTP 500 or above on the main frame, call `cb.onError` (lines 167-179).
- Console messages are logged in debug builds only (line 130). URLs are logged through `WebPolicy.redactUrl`.

### DownloadBridge

`DownloadBridge.save(name, mime, base64)` (line 43, annotated `@JavascriptInterface`) rejects a base64 string longer than `MAX_DOWNLOAD_BASE64_CHARS` before decoding (cap: 64 MB decoded, lines 61-65), sanitises the file name with `WebPolicy.safeFileName`, writes through `MediaStore.Downloads` on API 29 and above or the app's external Downloads folder below that (lines 67-85), then shows a toast.

## Who calls it

`MainActivity` implements `WebHostCallbacks` (`MainActivity.kt` line 90), calls `WebHost.configure(web, this, DownloadBridge(applicationContext))` (line 124) and `WebHost.blobScript` (line 240).

## Tests

- `apps/android/app/src/test/java/com/a30/executive/WebPolicyTest.kt` `blobScriptEscapes` (line 41) covers `blobScript`; the same file covers the `WebPolicy` helpers used here.
- `configure` and `DownloadBridge` have no unit test. `apps/android/app/src/androidTest/java/com/a30/executive/WebLoginTest.kt` is an instrumented test that needs the debug WebView bridge `configure` enables (comment on line 29); it skips without credentials.
