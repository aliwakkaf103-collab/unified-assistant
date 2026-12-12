# `apps/web/src/analytics.ts`

PostHog wiring for the web app. It installs a queue stub first, loads the real library only when a project token is found, and scrubs URLs before any event leaves the browser.

## Exports

| Export | What it does |
|---|---|
| `PostHogClient` (interface) | The subset of the PostHog API the file uses: `identify`, `reset`, `capture`, `init`. |
| `ensurePostHogStub()` | Installs `window.posthog` as an array with queuing methods, without loading `array.js`. Calls made before init sit in the queue and are replayed when init injects the real script, so early-boot events are not lost. Returns `null` outside a browser. |
| `scrubEvent(event)` | PostHog `before_send` hook. Cuts query string and hash from `$current_url`, `$referrer`, `$initial_referrer`, `$initial_current_url`. Passes `null` and events without `properties` through unchanged. |
| `initializePostHog()` | Looks for a project token in this order: `VITE_POSTHOG_PROJECT_TOKEN`, then `/analytics-config`, then `<VITE_API_URL or /api/v1>/analytics/config`. The two config fetches time out after 1800 ms. With no token it returns and sends nothing (it logs a warning only when `import.meta.env.DEV`). Host defaults to `https://us.i.posthog.com` unless `VITE_POSTHOG_HOST` or the config says otherwise. |
| `identifyUser(distinctId)` | Calls `identify` on the stub. Empty id is ignored. |
| `resetAnalytics()` | Calls `reset` on the stub. |
| `captureEvent(event, properties = {})` | Calls `capture` on the stub. |

## Privacy settings (in `installPostHog`)

`autocapture: false`, `disable_session_recording: true`, `disable_surveys: true`, `mask_all_text: true`, `mask_all_element_attributes: true`, `before_send: scrubEvent`. The source comment gives the reason: chat content is on screen.

## Who imports it

- `main.tsx`: `initializePostHog` (called when the browser goes idle, after the first render).
- `App.tsx`: `captureEvent`, `identifyUser`, `resetAnalytics`.
- `errorReporting.ts`: `captureEvent`, to send `web_error` events (see [errorReporting.md](errorReporting.md)).

## Tests

- `analyticsScrub.test.ts` pins `scrubEvent` only. See [analyticsScrub.md](analyticsScrub.md).
- Not verified: no test in `src/` calls `initializePostHog`, `ensurePostHogStub`, `identifyUser`, `resetAnalytics` or `captureEvent` directly. `errorReporting.test.ts` exercises `captureEvent` indirectly through `reportError`; I did not read how it stubs it.

## Not verified

Whether the three token sources are set in production. Check `render.yaml` and the API's `/analytics/config` route (`apps/api/app/analytics.py`).
