# AuthScreen

Developer page for `apps/web/src/screens/AuthScreen.tsx` (369 lines at base `64bee44`).
The screen is the web app's login / register / password-reset screen. It is a single
exported component, `AuthScreen({ onAuthenticated, sessionExpired = false })`, plus one
exported helper, `isAndroidAppWebView()`.

## What the screen shows

`AuthScreen` renders a centred card (`Card` with class `login-card`, max width 440px)
inside `<main id="main-content">`. It has three modes, held in state as `AuthMode`
(`"login" | "register" | "reset"`):

- **Login** (default): email + password fields and a submit button. The initial mode
  is `"reset"` when a reset token is present (`window.__A30_PASSWORD_RESET_TOKEN__`),
  `"register"` when the path is `/register` or `/signup`, otherwise `"login"`.
- **Register**: display name, workspace name, workspace slug (auto-filled from the
  workspace name via `toWorkspaceSlug`, editable, `pattern="[a-z0-9]+(?:-[a-z0-9]+)*"`,
  min length 2, max length 64), invite code (pre-filled from the `?invite=` query
  parameter), email, a "send email code" button, and a 6-digit email-code field
  (`pattern="[0-9]{6}"`, digits only). Register requires a workspace slug of at least
  2 characters after normalisation, otherwise it shows `authSlugInvalid`.
- **Reset**: without a token, an email field and a request button; with a token, new
  password + confirm password fields (min length 8, max length 128) and a submit button.
  Mismatched passwords show `authResetMismatch` without calling the API.

Common elements in all modes:

- A language toggle button (top right) switching `ar`/`en` via `useI18n()`'s `setLang`,
  labelled by `LangToggleLabel`.
- A single `h1`: the login, register or reset title for the current mode.
- A session-expired info banner (`StateBanner`, id `auth-session-expired`) when the
  `sessionExpired` prop is true and it has not been dismissed; its copy comes from
  `SESSION_EXPIRED_COPY` in `../api/sessionExpiry` (Arabic: "انتهت جلستك. سجّل الدخول
  من جديد لتكمّل.", English: "Your session expired. Sign in again to continue.").
- Error (`StateBanner` tone `error`, id `auth-error`) and success (`StateBanner` tone
  `success`, id `auth-success`) banners.
- A `WakingHint` shown while `loading` is true.
- A show/hide password toggle (B017) next to the password field, with
  `aria-pressed`; the button label switches between `showPassword` and
  `hidePassword`. Password fields have `minLength={8}`.
- A Google sign-in button (`data-testid="google-signin"`, label `authGoogleSignIn` in
  login mode, `authGoogleSignUp` in register mode) — hidden in reset mode and hidden
  entirely inside the Android wrapper WebView (see below).
- Mode-switch links at the bottom: login <-> register, and a link to reset mode.
  Switching mode clears error/success and dismisses the session-expired banner.

Other behaviour, all read from `AuthScreen.tsx`:

- On mount the screen adds the `auth-screen` class to `document.body` and removes it
  on unmount (the stylesheet hook that replaces `body:has(.login-card)`).
- HTML5 validation messages are localised: `handleInvalid`/`clearCustomValidity` set
  app-locale custom validity messages (`fieldRequired`, `fieldEmailInvalid`,
  `fieldTooShort`, `fieldPatternInvalid`) instead of the browser-locale bubbles.
- The Android wrapper appends `A30AndroidApp/<version>` to the WebView user agent.
  `isAndroidAppWebView()` checks for that marker; when true the Google button is
  hidden because Google sign-in cannot complete inside the wrapper (the flow leaves
  the app and the session lands in the system browser) — decision recorded as v1 in
  the source comment.
- On a Google return, the screen reads `window.__A30_GOOGLE_TICKET__` /
  `window.__A30_GOOGLE_ERROR__` (set by the wrapper / redirect page) and deletes them.
  Error values map to copy: `"closed"` or `"locked"` -> `authRegistrationClosed`,
  `"cancelled"` -> `authGoogleCancelled`, anything else -> `authGoogleFailed`.

## API calls

All calls go through `apiFetch` from `../api/client`. On success the login and Google
flows store the returned tokens with `storeAuthTokens(session)` and call
`onAuthenticated()`. Errors from `ApiClientError` are shown as the server message,
except for the mapped codes below; non-API errors show `offlineRetry`.

| Call | When | Request body |
| --- | --- | --- |
| `POST /auth/session` | Login submit | `{ email, password }` |
| `POST /auth/register` | Register submit | `{ email, password, display_name, tenant_name, tenant_slug, invite_code? , email_code? }` (`invite_code` / `email_code` only when non-empty) |
| `POST /auth/register/code` | "Send email code" button | `{ email, invite_code? }` |
| `POST /auth/password-reset/request` | Reset submit, no token | `{ email }` |
| `POST /auth/password-reset/confirm` | Reset submit, with token | `{ token, password, password_confirmation }` |
| `GET /auth/google/start?cn=<challenge>` | Google button | none; returns `{ authorization_url }`, validated with `isGoogleAuthorizationUrl` from `./safeNav` before `window.location.assign` |
| `POST /auth/google/exchange` | Google return with a ticket | `{ ticket, nonce: takeGoogleNonce() }` — the nonce comes from `./googleNonce` (`beginGoogleNonce` creates it at start) |

Error-code mapping in `handleSubmit` (only the codes named in the source):

- `ACCESS_LOCKED` -> `authAccountLocked`
- `EMAIL_VERIFICATION_REQUIRED` -> `authEmailCodeInvalid`
- `REGISTRATION_CLOSED` -> `authRegistrationClosed`
- Reset mode + `SERVICE_UNAVAILABLE` -> `authResetUnavailable`
- Reset mode + `INVALID_RESET_TOKEN` -> `authResetTokenInvalid`
- Anything else from `ApiClientError` -> the server's own message.

Server-side behaviour behind these endpoints (rate limits, lockout rules, token
expiry, email delivery) is **not verified** — it was not read for this page; see
"Open items".

## Translation keys

Source: `apps/web/src/i18n/translations.ts` (1,994 lines at base `64bee44`), checked
against every `t("...")` call in `AuthScreen.tsx`. All 44 keys the screen uses exist
in `translations.ts` (both `ar` and `en` blocks — spot-checked values below; the
existence check covered every key, the value check did not read every string).

Titles and buttons: `authLoginTitle` ("تسجيل الدخول" / "Sign In"),
`authRegisterTitle` ("إنشاء حساب ومساحة عمل" / "Create Account & Workspace"),
`authResetTitle` ("استعادة كلمة المرور" / "Reset Password"), `signIn`, `register`,
`authGoogleSignIn` ("الدخول عبر Google" / "Sign in with Google"),
`authGoogleSignUp` ("إنشاء حساب عبر Google" / "Sign up with Google"),
`authSendEmailCode`, `authResetRequest`, `authResetSubmit`.

Fields: `email`, `password`, `displayName`, `workspaceName`, `workspaceSlug`,
`authSlugHint`, `authInviteCode`, `authInviteCodeHint`, `authEmailCode`,
`authResetPassword`, `authResetConfirmPassword`, `showPassword`, `hidePassword`
(the last two are chosen dynamically: `t(showPassword ? "hidePassword" : "showPassword")`).

Status and errors: `authRegisterDone`, `authResetDone`, `authResetSent`,
`authEmailCodeSent`, `authEmailCodeNeedEmail`, `authEmailCodeInvalid`,
`authAccountLocked`, `authRegistrationClosed`, `authGoogleCancelled`,
`authGoogleFailed`, `authSlugInvalid`, `authResetMismatch`, `authResetNotice`
("أدخل بريدك الإلكتروني وسنرسل رابطًا آمنًا إذا كان الحساب مسجلًا." /
"Enter your email and we will send a secure link if the account is registered."),
`authResetChoosePassword`, `authResetTokenInvalid`, `authResetUnavailable`,
`offlineRetry`.

Validation: `fieldRequired`, `fieldEmailInvalid`, `fieldTooShort`, `fieldPatternInvalid`.

Notes:

- `invite` is **not** a translation key: it is the `?invite=` URL query parameter
  name read with `URLSearchParams(...).get("invite")`. A naive grep for `t("...")`
  can match it inside `get("invite")`; it does not exist in `translations.ts` and
  the screen never calls `t("invite")`.
- The session-expired banner copy does **not** come from `translations.ts`; it comes
  from `SESSION_EXPIRED_COPY` in `apps/web/src/api/sessionExpiry.ts`.

## Tests

Test files that import and render `AuthScreen`, found in the repo tree at base
`64bee44` (`apps/web/src/screens/` unless noted). The tests were listed and their
`describe`/`it` names read; they were **not run** for this page.

- `AuthScreenH1.test.tsx` — "login screen heading": exactly one `h1` with the login
  title.
- `AuthEnterSubmitB018.test.tsx` — "B018: login fields submit with Enter": email and
  password inputs and a submit button share one form.
- `AuthRegisterForm.test.tsx` — "register form": email field comes before the
  send-code button and the code field after it; slug hint wired with
  `aria-describedby`, AR and EN present; login mode still shows the email field once.
- `AuthShowPasswordB017.test.tsx` — "B017: login show-password toggle": switches the
  password field between `password` and `text` with `aria-pressed`.
- `AuthGoogleButton.test.tsx` — "Google sign-in button vs the Android wrapper
  WebView": `isAndroidAppWebView` matches only the wrapper's UA marker; shows the
  Google button in a normal browser; hides it inside the Android wrapper.
- `AuthSessionExpired.test.tsx` — "session-expired notice on the login screen": shows
  the notice in the active language when the session expired; shows nothing on a
  normal visit; Arabic copy has no Latin letters; `App` wires and resets the flag
  (reads `../App.tsx` as raw source).
- `apps/web/tests/unit/auth-form-a11y.test.tsx` — "auth form accessibility (W06)":
  every label in the source has a matching input id; every input points at the error
  message through `aria-describedby`; `StateBanner` exposes the id on its alert
  element. (Reads `AuthScreen.tsx` as source text as well as rendering it.)
- `apps/web/tests/e2e/auth-screen-body-class.spec.ts` — Playwright: login screen sets
  `body.auth-screen`, hides the install banner, clears the flag after sign-in.

Related helper tests (they cover modules `AuthScreen` imports, not the screen itself):

- `googleNonce.test.ts` — nonce creation, one-time use, 10-minute expiry, corrupt
  storage, fresh nonce per sign-in.
- `safeNav.test.ts` — `isGoogleAuthorizationUrl` accepts the Google consent URL and
  rejects non-strings.
