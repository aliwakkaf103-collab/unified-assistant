# `apps/web/src/analyticsScrub.test.ts`

Unit test for `scrubEvent` from [`analytics.ts`](analytics.md). It is a test file: it exports nothing and no other file imports it. Vitest picks it up by name.

## What it pins

Imports only `scrubEvent` from `./analytics`.

1. "removes query strings, hashes and referrer queries from URLs": an event with `$current_url` `https://app.example/chat?token=abc#x` and `$referrer` `https://mail.example/?u=a@b.c` comes out as `https://app.example/chat` and `https://mail.example/`. A property that is not a URL key (`other: "keep?this"`) is left alone.
2. "passes null and property-less events through": `scrubEvent(null)` is `null`; `scrubEvent({ event: "x" })` equals `{ event: "x" }`.

## What it does not cover

- `$initial_referrer` and `$initial_current_url`, which `scrubEvent` also handles, have no assertion here.
- The privacy options in `installPostHog` (autocapture off, session recording off, masking) are not tested here.

Run only this file: `npx vitest run src/analyticsScrub.test.ts` from `apps/web`.
