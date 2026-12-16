# HttpTransport

Developer page for the Kotlin class `HttpTransport` in `apps/android/app/src/main/java/com/a30/executive/phonecontrol/HttpTransport.kt` (38 lines at base `35575ad`). `HttpTransport` is a `fun interface`; the file also holds the data classes `HttpRequest` and `HttpResponse` and the implementation `OkHttpTransport`.

## Job

A one-method seam so the phone-control code can be tested without a network. `HttpTransport.execute(request: HttpRequest): HttpResponse` is blocking and declares `@Throws(IOException::class)` (lines 13-17). Implementations throw `IOException` on network failure; callers map that to their own error outcome.

- `HttpRequest(method, url, headers, body: String?)` (line 10).
- `HttpResponse(code, body)` (line 11).

## OkHttpTransport

The production implementation (line 23). Its default client sets a 15 s connect timeout and a 30 s read timeout (lines 24-27) and has no interceptors. The comment on lines 19-22 gives the reason: the user session interceptor and the analytics interceptor must never see the device token. Note that `AppModule.provideOkHttpClient` is the client that does have those interceptors (`di/AppModule.kt` lines 42-43); `OkHttpTransport` deliberately does not use it.

`execute` copies headers onto the OkHttp request, sends a non-null body as `application/json`, and returns the status code and the body string (empty if none) (lines 29-37).

## Who calls it

- `DeviceApiClient` takes an `HttpTransport` in its constructor and is the only caller of `execute` (`DeviceApiClient.kt` lines 25, 40, 73).
- `OkHttpTransport()` is created in `PhoneControlService.kt` line 48 and `PhoneControlSection.kt` line 50.

## Tests

- No test covers `OkHttpTransport` itself.
- `FakeTransport` in `apps/android/app/src/test/java/com/a30/executive/phonecontrol/Fakes.kt` (line 5) implements the interface; it records requests and replays queued responses or throws queued `IOException`s. It backs `DeviceApiClientTest`, `DeviceTokenHandlingTest` and `DevicePollerTest`.
