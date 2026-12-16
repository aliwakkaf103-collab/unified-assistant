"""Offline MacroDroid pairing protocol draft. No dispatch, HTTP endpoint or phone access."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets

_ID = re.compile(r'[A-Za-z0-9-]{8,64}\Z')
_NONCE = re.compile(r'[a-f0-9]{32}\Z')
_TTL = 120


def _canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')


def _signature(body: dict, key: bytes) -> str:
    if type(key) is not bytes or len(key) != 32:
        raise ValueError('Expected an enrolled device key')
    return hmac.new(key, b'A30:phone-preview:v1\x00' + _canonical(body), hashlib.sha256).hexdigest()


def _validate(action, argument, packages):
    if not isinstance(argument, str) or not argument or len(argument) > 450 or not argument.isprintable():
        raise ValueError('Invalid action argument')
    if action == 'open_app' and re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:[.][A-Za-z][A-Za-z0-9_]*){1,8}', argument) and argument in packages:
        return
    if action == 'speak' and argument.strip():
        return
    raise ValueError('Action not allowed on this device')


def prepare(*, tenant: str, device: str, action: str, argument: str, packages: frozenset[str], key: bytes, now: int) -> dict:
    if not all(isinstance(x, str) and _ID.fullmatch(x) for x in (tenant, device)) or type(now) is not int:
        raise ValueError('Invalid enrolled scope')
    _validate(action, argument, packages)
    body = {'v': 1, 'tenant': tenant, 'device': device, 'action': action, 'argument': argument,
            'issued': now, 'expires': now + _TTL, 'nonce': secrets.token_hex(16)}
    return {'draft': body, 'signature': _signature(body, key)}


def verify_preview(envelope: dict, *, tenant: str, device: str, packages: frozenset[str], key: bytes, now: int) -> str:
    """Verify structure and scope and return only its digest, not a dispatch grant."""
    if not isinstance(envelope, dict) or set(envelope) != {'draft', 'signature'}:
        raise ValueError('Invalid draft envelope')
    body, sig = envelope['draft'], envelope['signature']
    if (not isinstance(body, dict) or set(body) != {'v','tenant','device','action','argument','issued','expires','nonce'}
            or type(body['v']) is not int or body['v'] != 1 or (body['tenant'], body['device']) != (tenant, device)
            or not all(isinstance(x, str) and _ID.fullmatch(x) for x in (tenant, device))
            or not isinstance(body['nonce'], str) or not _NONCE.fullmatch(body['nonce'])
            or any(type(x) is not int for x in (body['issued'], body['expires'], now))
            or body['expires'] != body['issued'] + _TTL or not body['issued'] <= now < body['expires']):
        raise ValueError('Invalid draft scope or time')
    _validate(body['action'], body['argument'], packages)
    if not isinstance(sig, str) or not re.fullmatch(r'[a-f0-9]{64}', sig) or not hmac.compare_digest(sig, _signature(body, key)):
        raise ValueError('Invalid draft signature')
    return hashlib.sha256(_canonical(body)).hexdigest()
