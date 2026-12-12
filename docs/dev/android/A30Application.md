# A30Application

Developer page for the Kotlin class `A30Application` in `apps/android/app/src/main/java/com/a30/executive/A30Application.kt` (28 lines at base `35575ad`).

## Job

The Android `Application` subclass. It is the Hilt root (`@HiltAndroidApp`, line 12), starts the three process-wide pieces at launch, and supplies WorkManager with a Hilt worker factory.

## Members

- `workerFactory: HiltWorkerFactory`, field-injected with `@Inject lateinit var` (lines 14-15).
- `onCreate()` (line 17), in this order:
  1. `A30Analytics.initialize(this)` (line 19, `analytics/A30Analytics.kt`).
  2. `NotificationChannels.registerAll(this)` (line 20, `services/Services.kt`).
  3. `SyncWorker.schedule(this)` (line 21, `services/Services.kt`).
- `workManagerConfiguration` (lines 24-27): implements `Configuration.Provider` and returns a builder with `workerFactory`, so `@HiltWorker` workers can be created.

## Who uses it

`AndroidManifest.xml` line 17 sets `android:name=".A30Application"` on the `<application>` element. The system instantiates it; no Kotlin code calls it.

## Tests

No unit test references it. `ManifestTest` (`apps/android/app/src/test/java/com/a30/executive/ManifestTest.kt`) reads permissions only, not the application class.
