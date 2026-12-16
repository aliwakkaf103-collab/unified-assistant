# Crypto vault (`apps/api/app/services/crypto_vault.py`)

Symmetric encryption for stored OAuth tokens. One file, 25 lines.
Verified against main `0ac4617a` (2026-12-05).

## What it does

- `_derive_fernet_key` (`crypto_vault.py:12`) builds a Fernet key by
  running PBKDF2-HMAC-SHA256 (100,000 iterations, fixed salt
  `a30-executive-vault-salt-v1`) over `OAUTH_TOKEN_ENCRYPTION_KEY`, falling
  back to `APP_SECRET_KEY`, then to `settings.secret_key`, and
  base64-url-encoding the 32-byte digest.
- `encrypt_secret(plaintext)` / `decrypt_secret(ciphertext)`
  (`crypto_vault.py:18`, `crypto_vault.py:23`) are thin wrappers over
  `cryptography.fernet.Fernet` with that derived key.

## Operational notes

- Because the key falls back to `APP_SECRET_KEY`, rotating the app secret
  without a dedicated `OAUTH_TOKEN_ENCRYPTION_KEY` makes every stored
  OAuth token undecryptable; the integrations must be reconnected.
  `OAUTH_TOKEN_ENCRYPTION_KEY` decouples token storage from session
  signing (see also [ENV_VARS_REFERENCE.md](../ENV_VARS_REFERENCE.md)).
- Fernet tokens are authenticated (AES-CBC + HMAC with a timestamp), so a
  tampered ciphertext raises `InvalidToken` rather than decrypting to
  garbage.

## What calls it

The OAuth integration flow in `apps/api/app/main.py`
(`finish_oauth_callback`, token storage and refresh paths) and
`apps/api/app/services/transactional_mail.py` for the Gmail send
connection.
