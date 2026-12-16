"""M6 slice 1: canonical hash and Ed25519 signature for published skill versions.

The private key comes only from the A30_SKILL_SIGNING_KEY env var (base64 of the 32-byte
seed). No key configured means versions are stored with a hash and no signature; that is
reported as "unsigned", never as valid.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def canonical_hash(manifest: dict[str, Any], description: str = "") -> str:
    payload = json.dumps({"manifest": manifest, "description": description or ""}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _private_key() -> Ed25519PrivateKey | None:
    raw = os.getenv("A30_SKILL_SIGNING_KEY", "").strip()
    if not raw:
        return None
    try:
        return Ed25519PrivateKey.from_private_bytes(base64.b64decode(raw, validate=True))
    except Exception:  # noqa: BLE001 - a bad key must not break publishing; it degrades to unsigned
        return None


def _key_id(key: Ed25519PrivateKey) -> str:
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(pub).hexdigest()[:16]


def sign_hash(digest: str) -> tuple[str | None, str | None]:
    """Return (signature_b64, key_id), or (None, None) when no usable key is configured."""
    key = _private_key()
    if key is None:
        return None, None
    return base64.b64encode(key.sign(digest.encode("ascii"))).decode("ascii"), _key_id(key)


def verify_version(digest: str, stored_hash: str | None, signature: str | None, key_id: str | None) -> str:
    """One of: unsigned, valid, hash_mismatch, invalid, no_key."""
    if stored_hash and stored_hash != digest:
        return "hash_mismatch"
    if not signature:
        return "unsigned"
    key = _private_key()
    if key is None:
        return "no_key"
    if key_id and key_id != _key_id(key):
        return "invalid"
    try:
        key.public_key().verify(base64.b64decode(signature), digest.encode("ascii"))
    except (InvalidSignature, ValueError):
        return "invalid"
    return "valid"
