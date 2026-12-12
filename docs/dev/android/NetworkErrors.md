# NetworkErrors

Developer page for the Kotlin file `apps/android/app/src/main/java/com/a30/executive/NetworkErrors.kt` (35 lines at base `35575ad`). It declares no class; the file name is the unit. Its only member is the top-level function `describeNetworkError`.

## Job

Turn an exception from an API call into a human-readable reason, in English or Arabic, so the UI never shows a bare "failed" (doc comment, line 9).

## Public function

`describeNetworkError(e: Throwable, lang: String = "en"): String` (line 10). Arabic is used only when `lang == "ar"`.

| Throwable | Message (English) |
| --- | --- |
| `HttpException` 401 | "Wrong email or password (HTTP 401)" |
| `HttpException` 429 | "Too many attempts, wait a bit (HTTP 429)" |
| `HttpException` 502, 503, 504 | "Server not ready yet, try again (HTTP <code>)" |
| other `HttpException` | the `message` field from the JSON error body (1-120 chars, regex on line 16), else "Server error", then " (HTTP <code>)" |
| `SocketTimeoutException` | "Timed out. The free server is waking up, try again in a minute (timeout)" |
| `UnknownHostException` | "No internet or server not reachable (DNS)" |
| `SSLException` | "Secure connection failed (SSL): <message>" |
| other `IOException` | "Network error: <message or class name>" |
| anything else | `localizedMessage` or the class name |

Order matters: `SocketTimeoutException`, `UnknownHostException` and `SSLException` are checked before the general `IOException` branch (lines 25-32).

## Who calls it

`MainActivity` calls it twice, both times to fill `statusMsg` with the current language (`MainActivity.kt` lines 387 and 428).

## Tests

`apps/android/app/src/test/java/com/a30/executive/NetworkErrorsTest.kt`: timeout mentions "waking", unknown host mentions "DNS", HTTP 401 reads as wrong password, and an Arabic 502 includes the code. The fifth test in that file, `defaultDebugUrlIsProd` (line 28), checks `BuildConfig.API_BASE_URL` and does not cover this function.
