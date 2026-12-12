from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any
from uuid import uuid4

from app.config import settings

try:
    from argon2 import PasswordHasher, Type
    from argon2.exceptions import InvalidHashError, VerifyMismatchError

    _ARGON2_HASHER: PasswordHasher | None = PasswordHasher(
        time_cost=3,
        memory_cost=65536,
        parallelism=2,
        hash_len=32,
        salt_len=16,
        type=Type.ID,
    )
except ImportError:  # pragma: no cover - fallback only in non-production minimal dev/test
    _ARGON2_HASHER = None
    InvalidHashError = Exception  # type: ignore[misc, assignment]
    VerifyMismatchError = Exception  # type: ignore[misc, assignment]


def hash_password(password: str, salt: str | None = None) -> str:
    if _ARGON2_HASHER is not None:
        return _ARGON2_HASHER.hash(password)
    if os.getenv("APP_ENV", settings.app_env).lower() in {"production", "staging"}:
        raise RuntimeError("argon2-cffi is required for password hashing in staging/production.")
    # Local minimal fallback using stdlib scrypt when argon2-cffi is not installed in dev/test
    salt_bytes = bytes.fromhex(salt) if salt else os.urandom(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt_bytes, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${salt_bytes.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        if stored_hash.startswith("$argon2id$"):
            if _ARGON2_HASHER is None:
                return False
            return bool(_ARGON2_HASHER.verify(stored_hash, password))
        if stored_hash.startswith("scrypt$"):
            _, salt_hex, expected_hex = stored_hash.split("$", 2)
            dk = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=16384, r=8, p=1, dklen=32)
            return hmac.compare_digest(dk.hex(), expected_hex)
        if stored_hash.startswith("pbkdf2_sha256$"):
            _, salt_hex, expected_hex = stored_hash.split("$", 2)
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 100_000)
            return hmac.compare_digest(dk.hex(), expected_hex)
        return False
    except (VerifyMismatchError, InvalidHashError, Exception):
        return False


def needs_rehash(stored_hash: str) -> bool:
    """Return True if stored_hash uses legacy PBKDF2/scrypt or outdated Argon2id parameters."""
    if _ARGON2_HASHER is not None:
        if not stored_hash.startswith("$argon2id$"):
            return True
        return bool(_ARGON2_HASHER.check_needs_rehash(stored_hash))
    return stored_hash.startswith("pbkdf2_sha256$")


def generate_refresh_token(*, user_id: str, tenant_id: str, ttl_seconds: int | None = None) -> str:
    """Create a signed, tenant-bound refresh token so RLS context is known before lookup."""
    now = int(time.time())
    ttl = ttl_seconds or settings.refresh_token_ttl_seconds
    payload = {
        "sub": str(user_id),
        "tenant_id": str(tenant_id),
        "jti": secrets.token_urlsafe(24),
        "iat": now,
        "exp": now + ttl,
    }
    body = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"r1.{body}".encode("ascii")
    secret = os.getenv("APP_SECRET_KEY", settings.secret_key)
    signature = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"r1.{body}.{_b64url_encode(signature)}"


def decode_refresh_token(token: str) -> dict[str, Any] | None:
    """Verify a refresh token and return its tenant identity before any RLS-protected query."""
    try:
        version, body, supplied_signature = token.split(".")
        if version != "r1":
            return None
        signing_input = f"{version}.{body}".encode("ascii")
        secret = os.getenv("APP_SECRET_KEY", settings.secret_key)
        expected = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(_b64url_encode(expected), supplied_signature):
            return None
        payload = json.loads(_b64url_decode(body).decode("utf-8"))
        if not isinstance(payload, dict):
            return None
        if int(payload.get("exp", 0)) <= int(time.time()):
            return None
        if not payload.get("sub") or not payload.get("tenant_id") or not payload.get("jti"):
            return None
        return payload
    except (ValueError, TypeError, UnicodeError, json.JSONDecodeError):
        return None
    except Exception:
        return None


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(payload: dict[str, Any], ttl_seconds: int | None = None) -> str:
    ttl = ttl_seconds or settings.access_token_ttl_seconds
    now = int(time.time())
    body = {**payload, "jti": str(uuid4()), "iat": now, "exp": now + ttl}
    secret = os.getenv("APP_SECRET_KEY", settings.secret_key)
    header_b64 = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    body_b64 = _b64url_encode(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{body_b64}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{body_b64}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header_b64, body_b64, sig_b64 = parts
        # A refresh token ("r1.<body>.<sig>") is signed over the same "<a>.<b>" shape with the same
        # key, so without this header check it would verify here and act as a 30-day access token
        # that survives logout and rotation. Require a real HS256 JWT header.
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        if not isinstance(header, dict) or header.get("alg") != "HS256":
            return None
        secret = os.getenv("APP_SECRET_KEY", settings.secret_key)
        signing_input = f"{header_b64}.{body_b64}".encode("ascii")
        expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(_b64url_encode(expected_sig), sig_b64):
            return None
        payload = json.loads(_b64url_decode(body_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None
