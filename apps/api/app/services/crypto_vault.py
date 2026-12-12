from __future__ import annotations

import base64
import hashlib
import os

from cryptography.fernet import Fernet

from app.config import settings


def _derive_fernet_key() -> bytes:
    secret = (os.getenv("OAUTH_TOKEN_ENCRYPTION_KEY") or os.getenv("APP_SECRET_KEY") or settings.secret_key).encode("utf-8")
    digest = hashlib.pbkdf2_hmac("sha256", secret, b"a30-executive-vault-salt-v1", 100_000, dklen=32)
    return base64.urlsafe_b64encode(digest)


def encrypt_secret(plaintext: str) -> str:
    f = Fernet(_derive_fernet_key())
    return f.encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str) -> str:
    f = Fernet(_derive_fernet_key())
    return f.decrypt(ciphertext.encode("ascii")).decode("utf-8")
