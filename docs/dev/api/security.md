# Password and token primitives (`apps/api/app/security.py`)

The password hashing, refresh/access token signing, and token-hashing
helpers used by the auth routes in `main.py` and the sessions module. One
file, 166 lines, standard library plus optional `argon2-cffi`. Verified
against main `0ac4617a` (2026-12-05).

## What it does

- Passwords: Argon2id is the only hash produced (`hash_password`,
  `security.py:33`), with parameters time_cost=3, memory_cost=65536,
  parallelism=2, hash_len=32, salt_len=16, type ID (`security.py:19-25`).
  A stdlib scrypt fallback exists for minimal dev/test environments only;
  in staging/production a missing `argon2-cffi` raises at hash time
  (`security.py:39-41`). `verify_password` (`security.py:44`) accepts
  Argon2id, `scrypt$` and `pbkdf2_sha256$` stored formats so legacy hashes
  still verify, and `needs_rehash` (`security.py:63`) flags anything that
  is not current-parameter Argon2id so login can re-hash.
- Refresh tokens: `generate_refresh_token` (`security.py:72`) builds an
  `r1.<b64url-payload>.<b64url-hmac>` token whose payload carries `sub`,
  `tenant_id`, `jti`, `iat`, `exp`. Embedding the tenant id lets the
  server set the RLS tenant context before any refresh-token lookup.
  `decode_refresh_token` (`security.py:90`) verifies the HMAC with
  `hmac.compare_digest`, then checks expiry and required claims.
- Access tokens: `create_access_token` (`security.py:132`) is a plain
  HS256 JWT (header `{"alg":"HS256","typ":"JWT"}`) with `jti`, `iat`,
  `exp` added to the caller's payload. `decode_access_token`
  (`security.py:144`) rejects anything without a real HS256 JWT header:
  a refresh token is signed over the same `<a>.<b>` shape with the same
  key, so without the header check it would verify here and act as a
  30-day access token that survives logout and rotation
  (comment at `security.py:147-151`).
- `generate_csrf_token` (`security.py:115`): 32-byte urlsafe token.
- `hash_token` (`security.py:119`): SHA-256 hex of a raw token; used
  wherever a token must be stored or keyed without keeping the raw value
  (refresh-token digests, email-code rate-limit keys, password-reset
  tokens).

## Key material

All signing and hashing keys come from `os.getenv("APP_SECRET_KEY",
settings.secret_key)` — the environment wins over the settings object
(`security.py:86`, `security.py:101`, `security.py:137`, `security.py:156`).
Rotating `APP_SECRET_KEY` invalidates every outstanding access and refresh
token at once.

## What calls it

`apps/api/app/main.py` auth routes (`create_session`, `refresh_session`,
`logout_session`, `confirm_password_reset`, registration), and
`apps/api/app/sessions_api.py`. `hash_token` is also used by the
rate-limit keys in `request_registration_code` and `request_password_reset`
(see [rate_limit.md](rate_limit.md)).
