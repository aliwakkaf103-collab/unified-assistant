# FailedSendActions

Developer page for `apps/web/src/screens/FailedSendActions.tsx` — the inline
Retry / Dismiss actions shown under a failed message bubble (W19).

## What the screen shows

`FailedSendActions` is a small presentational component, not a full route
screen. It renders a `<div className="msg-failed-actions">` containing two
buttons from `../components/ui` (`Button`):

- A primary button labelled with the `retry` translation key. Its `onClick`
  is the `onRetry` prop.
- A secondary button labelled with the `dismissFailed` translation key. Its
  `onClick` is the `onDismiss` prop.

Both buttons are disabled while `busy` is `true` — the comment at the top of
the file states: "Retry is disabled while a send is in flight."

## Props

The component is exported as `FailedSendActions` with these props
(`FailedSendActions.tsx`, lines 5–6):

| Prop | Type | Meaning |
| --- | --- | --- |
| `onRetry` | `() => void \| Promise<void>` | Called when the Retry button is clicked. |
| `onDismiss` | `() => void` | Called when the Dismiss button is clicked. |
| `busy` | `boolean` | When `true`, both buttons are disabled. |

The component itself holds no state and makes no routing decision. The parent
decides what retrying and dismissing actually do.

## API calls

None. `FailedSendActions.tsx` contains no `fetch`, no API client import and
no network call. All behaviour is delegated to the parent through the
`onRetry` and `onDismiss` callbacks, so any API call involved in retrying a
failed send happens in the parent component, not here.

## Translation keys

The component uses `useI18n()` from `../i18n/I18nContext` and calls `t()` with
two keys. Both keys exist in `apps/web/src/i18n/translations.ts` in the `ar`
and `en` objects of `TRANSLATIONS`:

| Key | Arabic (`ar`) | English (`en`) |
| --- | --- | --- |
| `retry` | "إعادة المحاولة" (line 219) | "Retry" (line 1217) |
| `dismissFailed` | "تجاهل" (line 778) | "Dismiss" (line 1776) |

Both keys are shared, generic keys — neither is specific to this component.
Nearby keys that look related but are **not** used by this component:
`retrySend` ("أعد الإرسال" / "Retry send", lines 776 / 1774) and `sendFailed`
("فشل الإرسال" / "Send failed", lines 777 / 1775).

## Tests

No test file covers this component. The `apps/web/src/screens/` directory
listing at base `64bee44` (checked via the GitHub tree page and the GitHub
contents API, 54 entries) contains `FailedSendActions.tsx` and no
`FailedSendActions.test.*` file, and no other test file in that directory is
named for it. Whether any test elsewhere in the repo renders this component
was not verified.
