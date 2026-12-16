# API error codes

Every error response from the API uses one envelope. Source:
`apps/api/app/envelope.py`, `error_response` (lines 79-100):

```json
{"error": {"code": "VALIDATION_ERROR", "message": "...", "details": {}},
 "meta": {"request_id": "...", "schema_version": "1.0"}}
```

- `code` is a stable machine code, never the HTTP reason phrase.
- `message` is scrubbed before it is sent: no stack traces, SQL text, file
  paths, or exception class names (source: `apps/api/app/envelope.py`, lines
  54-76, `_leaks` / `scrub_error_text`). A message that would leak is
  replaced with "Request could not be completed".
- `meta.request_id` echoes the client's `X-Request-ID` header when it is a
  safe token, otherwise a generated UUID (source: `apps/api/app/envelope.py`,
  lines 14-41).
- The OpenAPI schema documents this shape as `ErrorEnvelope` (source:
  `apps/api/app/envelope.py`, lines 149-168).

## How codes are produced

- Routes raise `ApiError(status_code, code, message, details)` (source:
  `apps/api/app/deps.py`, lines 23-30). The `ApiError` handler turns it into
  the envelope (source: `apps/api/app/main.py`, lines 308-318). A 429 from
  `ApiError` also sets a `Retry-After` header.
- FastAPI request-validation failures return 422 `VALIDATION_ERROR` with the
  field errors in `details` (source: `apps/api/app/main.py`, lines 320-327).
- A `StarletteHTTPException` is mapped by status to a code (source:
  `apps/api/app/main.py`, lines 328-345; the map is at lines 331-336).
- Any unhandled exception returns 500 `INTERNAL_ERROR` with the fixed
  message "An unexpected error occurred" (source: `apps/api/app/main.py`,
  lines 357-379).
- The body-size middleware builds its own 413 response without going through
  `error_response` (source: `apps/api/app/body_size_mw.py`, lines 76-83).

"First seen" below is the first occurrence found in the code at base commit
`a0ebc176`; most codes are raised in many places. Paths are under
`apps/api/app/` unless noted.

## Table

| Code | HTTP | Meaning / example message | First seen |
|---|---|---|---|
| `ACCESS_LOCKED` | 403 | Access is temporarily restricted | `deps.py:87` |
| `BAD_REQUEST` | 400 | Generic 400 from the status map; no route raises it directly | `main.py:332` |
| `CHILD_CAP_REACHED` | 409 | A plan can have at most N child tasks | `services/task_tree.py:76` |
| `COMMAND_NOT_ALLOWED` | 400 | Command kind is not on the device-command allowlist | `device_pairing.py:190` |
| `CONFLICT` | 409 | The request conflicts with current state, e.g. "Archived definitions cannot be disabled" | `agent_definition_ops.py:84` |
| `CSRF_FAILED` | 403 | Missing or invalid CSRF token | `deps.py:38` |
| `EMAIL_VERIFICATION_REQUIRED` | 403 | Enter the verification code sent to your email | `main.py:546` |
| `GONE` | 410 | Generic 410 from the status map; no route raises it directly | `main.py:333` |
| `GOOGLE_SIGNIN_NOT_CONFIGURED` | 501 | Sign in with Google is not configured yet | `main.py:1016` |
| `HANDOFF_CAP_REACHED` | 409 | A task can receive at most N handoffs | `services/task_tree.py:213` |
| `HTTP_ERROR` | any | Fallback for a status with no entry in the status map | `main.py:341` |
| `INTERNAL_ERROR` | 500 | An unexpected error occurred (fixed message) | `main.py:379` |
| `INVALID_CREDENTIALS` | 403 | Current password is incorrect | `sessions_api.py:173` |
| `INVALID_PAIRING_CODE` | 400 | Pairing code is invalid, expired or already used | `device_pairing.py:114` |
| `INVALID_RESET_TOKEN` | 400 | The reset link is invalid, expired, or already used | `main.py:1474` |
| `LLM_QUOTA_EXHAUSTED` | 503 | The assistant is temporarily unavailable. Please try again soon. Sets `Retry-After` | `quota_api.py:29` |
| `MAINTENANCE_MODE` | 503 | The service is temporarily unavailable for a scheduled database migration | `main.py:287` |
| `METHOD_NOT_ALLOWED` | 405 | Generic 405 from the status map; no route raises it directly | `main.py:332` |
| `NOT_FOUND` | 404 | The named thing does not exist, e.g. "Agent definition not found" | `agent_definition_ops.py:31` |
| `NO_RESULT` | 409 | Task has no result to review | `services/task_review.py:174` |
| `PAYLOAD_TOO_LARGE` | 413 | A limit was exceeded, e.g. "At most N rows per import", "Image is larger than 4 MB" | `contacts_import.py:60` |
| `PLAN_APPROVAL_REQUIRED` | 409 | The plan needs approval before any task can run | `services/plan_gate.py:187` |
| `PLAN_NOT_PENDING` | 409 | Plan is not awaiting approval | `services/plan_gate.py:150` |
| `POLICY_DENIED` | 403 | The caller lacks permission, e.g. "Owner account only" | `audit_export.py:29` |
| `RATE_LIMITED` | 429 | Too many requests; sets a `Retry-After` header | `device_pairing.py:113` |
| `REGISTRATION_CLOSED` | 403 | Registration is temporarily closed | `main.py:642` |
| `REQUEST_TIMEOUT` | 408 | Generic 408 from the status map; no route raises it directly | `main.py:333` |
| `REQUEST_TOO_LARGE` | 413 | Request body exceeds the route's KiB limit; built by the body-size middleware, not `error_response` | `body_size_mw.py:76` |
| `REVIEW_EXHAUSTED` | 409 | Review already failed after the one allowed retry; no further retry | `services/task_review.py:185` |
| `SERVICE_UNAVAILABLE` | 503 | A dependency is not ready, e.g. "Database is not ready" | `main.py:495` |
| `UNAUTHENTICATED` | 401 | Invalid or expired credentials, code, ticket, or token | `backup_status.py:48` |
| `UNSUPPORTED_MEDIA_TYPE` | 415 | Generic 415 from the status map; no route raises it directly | `main.py:333` |
| `UPSTREAM_ERROR` | 502 | An upstream call failed, e.g. "Embedding failed; the previous index was kept" | `documents_reindex.py:84` |
| `UPSTREAM_TIMEOUT` | 504 | Generic 504 from the status map; no route raises it directly | `main.py:334` |
| `UPSTREAM_UNAVAILABLE` | 502 | An upstream service is unavailable, e.g. voice transcription | `main.py:3550` |
| `VALIDATION_ERROR` | 400 or 422 | Bad input; 422 is also used for FastAPI request-validation failures | `agent_registry.py:165` |
| `WEAK_PASSWORD` | 422 | Password is too common or contains your email address | `main.py:632` |

## Notes

- `VALIDATION_ERROR` is the only code used at two statuses: 400 for
  application-level checks and 422 for FastAPI request-validation failures.
- `REQUEST_TOO_LARGE` (413, body-size middleware) and `PAYLOAD_TOO_LARGE`
  (413, `ApiError`) are different codes for different limits; do not merge
  them.
- `SERVICE_UNAVAILABLE` (503) is also raised directly in five places; the
  readiness endpoint uses it when the database is not ready
  (`apps/api/app/main.py:495`).
- The status map in `http_error_handler` (`apps/api/app/main.py:331-336`) is
  the only place `BAD_REQUEST`, `METHOD_NOT_ALLOWED`, `REQUEST_TIMEOUT`,
  `GONE`, `UNSUPPORTED_MEDIA_TYPE`, `UPSTREAM_TIMEOUT`, and the `HTTP_ERROR`
  fallback come from. If a route raises one of those statuses as an
  `HTTPException`, the client sees the mapped code, not the status text.
