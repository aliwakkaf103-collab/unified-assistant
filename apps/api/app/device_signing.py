"""Ed25519 signatures for device commands (M1 hardening).

The server signs every queued command with a private key that only the server
holds. The phone pins the matching public key when it pairs and refuses any
polled command whose signature does not verify. A forged or edited queue row
(database tamper, proxy tamper) then cannot make the phone act.

The key comes from A30_DEVICE_SIGNING_KEY: a base64 (standard or urlsafe)
32-byte Ed25519 seed. With the variable unset, signing is off: commands are
stored with no signature and the pairing reply carries no public key, so the
current Android build keeps working. Nothing here logs or returns the seed.
"""
from __future__ import annotations

import base64
import json
import os
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

SIGNATURE_ALG = "ed25519"
MESSAGE_VERSION = 1


def _b64decode(value: str) -> bytes:
    raw = value.strip()
    raw += "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode(raw.replace("+", "-").replace("/", "_"))


def _load_key() -> Ed25519PrivateKey | None:
    raw = os.getenv("A30_DEVICE_SIGNING_KEY", "").strip()
    if not raw:
        return None
    try:
        seed = _b64decode(raw)
        if len(seed) != 32:
            return None
        return Ed25519PrivateKey.from_private_bytes(seed)
    except Exception:
        return None


def signing_enabled() -> bool:
    return _load_key() is not None


def public_key_b64() -> str | None:
    """Raw 32-byte public key, standard base64, for the phone to pin. None when signing is off."""
    key = _load_key()
    if key is None:
        return None
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode("ascii")


def canonical_message(*, tenant_id: str, device_id: str, command_id: str, kind: str, payload: dict[str, Any], created_at: str) -> bytes:
    """Stable bytes the signature covers. expires_at is left out on purpose: approval restarts it."""
    body = {
        "v": MESSAGE_VERSION,
        "tenant_id": tenant_id,
        "device_id": device_id,
        "command_id": command_id,
        "kind": kind,
        "payload": payload,
        "created_at": created_at,
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def sign_command(**fields: Any) -> str | None:
    key = _load_key()
    if key is None:
        return None
    return base64.b64encode(key.sign(canonical_message(**fields))).decode("ascii")


def verify_command(public_key_b64_value: str, signature_b64: str, **fields: Any) -> bool:
    try:
        pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64_value))
        pub.verify(base64.b64decode(signature_b64), canonical_message(**fields))
        return True
    except Exception:
        return False
