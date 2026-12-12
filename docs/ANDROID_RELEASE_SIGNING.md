# Android release signing: placeholders and plan (not applied)

Status: **v1 ships unsigned on purpose and nothing here is wired in.** The release build in
`apps/android/app/build.gradle.kts` has minify and shrink only and no `signingConfig`
(guarded by `tests/unit/test_android_release_config_b7.py`). The owner installs the **debug** APK
from the `A30-debug-apk` artifact (`docs/ANDROID_INSTALL.md`); Android signs that one with its own debug key.
This page is the plan for the day a signed release APK is wanted. It holds placeholders only: no key,
no password, no keystore, and no real alias. This repo is public.

> ملخص عربي: النسخة الأولى غير موقّعة عمدًا ولا شيء هنا مفعّل. عندما تريد نسخة release موقّعة: أنشئ
> مفتاحًا مرة واحدة على جهازك (مجانًا)، احفظه خارج المستودع مع نسخة احتياطية، وضع كلمات المرور في
> أسرار GitHub فقط. إذا ضاع المفتاح لا يمكن تحديث التطبيق المثبّت بنفس الحزمة.

## What signing costs

Nothing. A self-signed key made with `keytool` is free, and a signed APK can be sideloaded. A Play Store
listing needs a paid developer account and is out of scope for the free-tier rule.

## 1. Create the key once (on the owner's computer, never in CI)

```bash
keytool -genkeypair -v -keystore PATH-OUTSIDE-THE-REPO/a30-release.jks \
  -alias YOUR_KEY_ALIAS -keyalg RSA -keysize 4096 -validity 10000
```

- `keytool` asks for the store password, the key password and a name. Type them yourself; do not put them in a command line, a file in the repo or a chat.
- `*.jks` and `*.keystore` are already in the root `.gitignore`. A test also fails if one appears under `apps/android/`.
- Make **two offline copies** (for example an encrypted drive and a second place). If the key is lost, an installed app can never be updated in place: the owner would have to uninstall and reinstall.

## 2. Names for the secrets (values never go in the repo)

| GitHub Actions secret | What it holds |
|---|---|
| `A30_KEYSTORE_B64` | the `.jks` file, base64 encoded (`base64 -w0 a30-release.jks`) |
| `A30_KEYSTORE_PASSWORD` | the store password |
| `A30_KEY_ALIAS` | the alias given to `keytool` |
| `A30_KEY_PASSWORD` | the key password |

Add them under the repo's Settings, Secrets and variables, Actions. Do not reuse these names for anything else.

## 3. Proposed wiring (placeholder, NOT applied)

A later patch would add this to `apps/android/app/build.gradle.kts`. It reads only environment variables or
Gradle properties and stays unsigned when they are missing, so the existing CI release step (`assembleRelease`
in `a30-source-validation.yml`) keeps working without secrets:

```kotlin
val keystorePath = providers.gradleProperty("A30_KEYSTORE_PATH").orNull ?: System.getenv("A30_KEYSTORE_PATH")

android {
    signingConfigs {
        if (!keystorePath.isNullOrBlank()) {
            create("release") {
                storeFile = file(keystorePath)
                storePassword = System.getenv("A30_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("A30_KEY_ALIAS")
                keyPassword = System.getenv("A30_KEY_PASSWORD")
            }
        }
    }
    buildTypes {
        release {
            signingConfigs.findByName("release")?.let { signingConfig = it }
        }
    }
}
```

And in a signing-only workflow step, decode the secret to a temporary file and set `A30_KEYSTORE_PATH` to it:

```bash
echo "$A30_KEYSTORE_B64" | base64 -d > "$RUNNER_TEMP/a30-release.jks"
A30_KEYSTORE_PATH="$RUNNER_TEMP/a30-release.jks" A30_API_BASE_URL=https://YOUR_API_HOST/api/v1/ \
  gradle --no-daemon assembleRelease
```

Rules the release config test already enforces and any wiring must keep: every password, alias and store file
comes from `getenv` or `gradleProperty`, never a literal; release stays minified and not debuggable; the API URL is https.

## 4. Before the first signed release

1. Do the owner phone test on the debug APK first (`docs/OWNER_PHONE_STEPS_AR.md`). Signing does not fix an app bug.
2. A signed release is a **new key identity**: a debug build already installed on the phone has a different signature, so Android refuses to update it. Uninstall the debug app first (its local data goes with it).
3. Check the signature with `apksigner verify --print-certs app-release.apk` (Android build-tools) and keep the certificate SHA-256 in the owner's notes.
4. `versionCode` must go up for every update (`app/build.gradle.kts`, today 3).

## 5. Not done

- No keystore exists. No secret is set. The Gradle snippet above is not in the build.
- Nothing here was built or tested. Verify with a CI run on a branch before relying on it.
