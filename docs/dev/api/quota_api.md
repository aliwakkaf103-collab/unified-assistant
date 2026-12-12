# `quota_api.py` — LLM quota exhaustion handler

Source module: `apps/api/app/quota_api.py` (33 lines). It defines no routes
and no database access. Its only job is to turn an LLM provider quota
failure into a clean, user-safe HTTP 503 (S34).

## What it does

`register_quota_handler(app)` registers one FastAPI exception handler,
`llm_quota_exhausted_handler`, for `LLMQuotaExhausted` (source:
`apps/api/app/quota_api.py`, `register_quota_handler`). When the exception
reaches the app, the handler:

- reads `exc.retry_after_seconds` and uses it as the `Retry-After` value;
  when it is missing or not positive, it falls back to
  `DEFAULT_RETRY_AFTER_SECONDS = 60` (source: `apps/api/app/quota_api.py`,
  `register_quota_handler`, `llm_quota_exhausted_handler`,
  `DEFAULT_RETRY_AFTER_SECONDS`);
- builds the body with `error_response` from `app.envelope` — status 503,
  code `LLM_QUOTA_EXHAUSTED`, fixed message "The assistant is temporarily
  unavailable. Please try again soon." (source:
  `apps/api/app/quota_api.py`, `llm_quota_exhausted_handler`;
  `apps/api/app/envelope.py`, `error_response`). The provider's own message
  is never copied into the body, so no provider text or stack leaks to the
  client;
- sets the `Retry-After` response header to the chosen number of seconds
  (source: `apps/api/app/quota_api.py`, `llm_quota_exhausted_handler`).

## Routes / entry points

None. This module registers no `@app.get` / `@app.post` route and no
router. Its single entry point is `register_quota_handler(app)`, called
once at startup (source: `apps/api/app/main.py`, line 5198,
`register_quota_handler(app)`; imported at `apps/api/app/main.py`,
line 185). It fires for any request whose handling raises
`LLMQuotaExhausted`, whatever the route.

## What calls it / where the exception comes from

- Registration: `apps/api/app/main.py`, `register_quota_handler(app)`
  (line 5198).
- The exception type, `LLMQuotaExhausted`, is defined in
  `packages/providers/providers/llm.py`, `LLMQuotaExhausted`, carrying
  `retry_after_seconds`. It is raised there when the provider reports
  `insufficient_quota` / `credit_balance_exhausted`, and when every retry
  comes back 429 (source: `packages/providers/providers/llm.py`,
  `LLMQuotaExhausted`).
- The chat flow is the path that surfaces it: `apps/api/app/main.py`
  catches the reply-generation exception and re-raises it unchanged when
  it is an `LLMQuotaExhausted`, so the client gets the 503 instead of a
  silent no-reply or a fallback bubble (source: `apps/api/app/main.py`,
  lines 3771-3774). Any other provider failure takes the fallback-bubble
  path instead.

Not to be confused with `skill_quota_guard` in `app.skill_foundry_api`
(source: `apps/api/app/main.py`, line 141) — that is a separate skill-usage
quota check, not the LLM provider quota handled here.

## What it reads and writes

- Reads: only `exc.retry_after_seconds` on the raised exception, plus the
  imported `error_response` helper (source: `apps/api/app/quota_api.py`,
  `llm_quota_exhausted_handler`).
- Writes: only the HTTP response — a 503 envelope body via
  `error_response` and a `Retry-After` header (source:
  `apps/api/app/quota_api.py`, `llm_quota_exhausted_handler`). It reads
  from and writes to no database, file, cache, or queue.

## Tests

No test file names this module or `register_quota_handler` directly (checked
`tests/unit/test_llm_quota_s34.py`, `tests/unit/test_quota_api.py`,
`tests/unit/test_quota_exhausted_s34.py`,
`tests/unit/test_llm_quota_exhausted.py` — all 404 on current main; no
`quota` entry in the `tests/unit/` listing). The handler is covered
end-to-end through the app instead:

- `tests/unit/test_chat_reply_fallback.py`,
  `TestChatReplyFallback.test_quota_exhaustion_still_returns_503_with_retry_copy`:
  patches `_generate_chat_reply` to raise `LLMQuotaExhausted`, posts a chat
  message, and asserts a 503 whose body has
  `error.code == "LLM_QUOTA_EXHAUSTED"` and that no message is stored, so
  the client keeps the text in a retryable failed bubble (source:
  `tests/unit/test_chat_reply_fallback.py`,
  `test_quota_exhaustion_still_returns_503_with_retry_copy`). The test
  imports `app.main`, so it exercises this handler only because
  `register_quota_handler(app)` runs at app startup (source:
  `tests/unit/test_chat_reply_fallback.py`, `TestChatReplyFallback`;
  `apps/api/app/main.py`, line 5198).

The tests were not run for this page; coverage is stated from the test
source, not from a test run.
