# `apps/web/src/errorReporting.ts`

Failure reporting with no personal data. Events carry only: kind, error class name, HTTP status, API error code, method, and a path with ids and query removed. Never the message, stack, headers, body or user id.

Sink: `captureEvent("web_error", payload)` from [analytics.md](analytics.md) (queued by the stub until PostHog loads), plus a `console.warn("[a30:error]", ...)` line.

## Exports

| Export | What it does |
|---|---|
| `ErrorKind` | `"window_error" \| "unhandled_rejection" \| "render" \| "api_failure"`. |
| `SafeErrorInfo` | Allowed fields: `name`, `status`, `code`, `method`, `path`, `online`. |
| `normalizePath(path)` | Drops host, query and hash. Replaces UUID, all-digit and 16+ hex-character segments with `:id`. |
| `reportError(kind, info)` | Builds the payload. `code` is kept only if it matches `^[A-Z_]{1,40}$`; `method` is upper-cased; `path` goes through `normalizePath`. Drops a repeat of an identical payload and stops after 20 events per session (`MAX_EVENTS_PER_SESSION`). Never throws. |
| `reportApiFailure(method, path, status, code?)` | Reports kind `api_failure` only for status `0` (unreachable) or `>= 500`. 4xx are ignored as expected outcomes. Adds `online` from `navigator.onLine`. |
| `installGlobalErrorReporting()` | Once per page, listens for `error` and `unhandledrejection` and reports the error class name only (`/^[A-Za-z]{1,40}$/`, else `"Error"`). |
| `resetErrorReportingForTests()` | Clears the counters and the installed flag. |

## Who imports it

- `main.tsx`: `installGlobalErrorReporting`.
- `api/client.ts`: `reportApiFailure`.
- `wave8/ErrorScreens.tsx`: `reportError`, used by the error boundary (kind `render`).

## Tests

`errorReporting.test.ts`: path normalizing; unhandled errors by class name only; unhandled rejections the same way; 5xx and network failures reported but not 4xx; dedupe and session cap; `apiFetch` reports a 500 without leaking the body or query; `apiFetch` reports an unreachable server once after the quiet retry.

## Call sites (checked)

- `api/client.ts`: `reportApiFailure(method, input, 0, "NETWORK_ERROR")` at line 236 (unreachable server), and `reportApiFailure(method, path, res.status, code)` at lines 305 and 354.
- `wave8/ErrorScreens.tsx` line 68: `reportError("render", { name })`.
