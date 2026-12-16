# Security headers middleware (`apps/api/app/security_headers_mw.py`)

S10: a pure-ASGI middleware that adds baseline security headers to every
API response. One file, 38 lines, no imports beyond `__future__`. Verified
against main `0ac4617a` (2026-12-05).

## What it does

`SecurityHeadersMiddleware` (`security_headers_mw.py:15`) wraps the ASGI
`send` callable and, on `http.response.start`, appends any header the
handler did not already set (`present` check at `security_headers_mw.py:29-36`,
so a route can always override). Non-HTTP scopes pass through untouched.

Headers added (`BASE_HEADERS`, `security_headers_mw.py:5-10`):

| Header | Value |
|---|---|
| `x-content-type-options` | `nosniff` |
| `x-frame-options` | `DENY` |
| `referrer-policy` | `strict-origin-when-cross-origin` |
| `strict-transport-security` | `max-age=31536000; includeSubDomains` |
| `content-security-policy` | `default-src 'none'; frame-ancestors 'none'` (`API_CSP`, `security_headers_mw.py:11`) |

The CSP is skipped for paths under `/api/v1/docs` and `/api/v1/redoc`
(`DOCS_PREFIXES`, `security_headers_mw.py:12`): Swagger UI loads scripts,
so a strict CSP would break it. Those docs paths are themselves only
mounted outside production (see [main.md](main.md)).

## What calls it

Registered once from `apps/api/app/main.py:427`, after the
`@app.middleware("http")` stack, so it is outermost relative to them and
covers their short-circuit responses (429 rate limits, 503 maintenance).
Only `SessionHintMiddleware` sits outside it (`main.py:428`).
