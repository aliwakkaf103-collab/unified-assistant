# AppModule

Developer page for the Kotlin `object AppModule` in `apps/android/app/src/main/java/com/a30/executive/di/AppModule.kt` (89 lines at base `35575ad`).

## Job

The Hilt module that provides the app's singletons: the Room database, the OkHttp client with session handling, and the Retrofit API service. Annotated `@Module` and `@InstallIn(SingletonComponent::class)` (lines 26-27).

## Provided objects

| Function | Provides | Notes |
| --- | --- | --- |
| `provideDatabase(context)` (line 31) | `A30Database` | Room database file `a30_executive.db` |
| `provideOkHttpClient(tokenStore)` (line 36) | `OkHttpClient` | see below |
| `provideApiService(client)` (line 82) | `A30ApiService` | Retrofit with `BuildConfig.API_BASE_URL` and a Gson converter |

### The OkHttp client

Base client (lines 37-44): connect timeout 60 s, read timeout 90 s, call timeout 120 s, `retryOnConnectionFailure(true)`, interceptors `AuthInterceptor(tokenStore)` then `PostHogOkHttpInterceptor()`. The long timeouts match the free server waking from sleep.

A second Retrofit instance, built on the base client, creates a `refreshApi` (lines 46-51). The final client adds a `SessionAuthenticator` (lines 53-76): on 401 it calls `refreshApi.refresh(RefreshRequest(refresh))` inside `runBlocking`, saves the new session through `tokenStore.saveSession` and returns the new access token, or null on any exception. When the session expires it clears the token store and calls `A30Analytics.reset()`. Using the base client for refresh keeps the refresh call free of the authenticator.

## Who uses it

Hilt calls these `@Provides` functions when something requests their types; no code references `AppModule` by name. `A30Application` is the Hilt root (`A30Application.kt` line 12).

The phone-control path does not use this client: `OkHttpTransport` builds its own client without interceptors (`phonecontrol/HttpTransport.kt` lines 19-27).

## Tests

No unit test covers `AppModule`. The only test that touches `BuildConfig.API_BASE_URL` is `NetworkErrorsTest.defaultDebugUrlIsProd` (`apps/android/app/src/test/java/com/a30/executive/NetworkErrorsTest.kt` line 28).
